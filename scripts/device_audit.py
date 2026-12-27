#!/usr/bin/env python3
"""Connect to Android, inspect launcher coverage, and install a signed icon pack."""

import argparse
import getpass
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from build_iconpack import SKILL_ROOT, collect_icons, find_sdk

COMPONENT = re.compile(r"[\w.]+/[\w.$]+")
CONFIG = SKILL_ROOT / "config" / "mappings.json"


def adb():
    for base in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
                 Path.home() / "Library/Android/sdk"):
        if base:
            path = Path(base) / "platform-tools/adb"
            if path.is_file():
                return str(path)
    return "adb"


def run(args, **kwargs):
    result = subprocess.run(args, capture_output=True, text=True, **kwargs)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "命令执行失败")
    return result.stdout.strip()


def connected_devices(server):
    lines = run([*server, "devices", "-l"], timeout=15).splitlines()
    return [line.split() for line in lines[1:] if line.strip()]


def select_device(server, serial):
    rows = connected_devices(server)
    available = [row[0] for row in rows if len(row) >= 2 and row[1] == "device"]
    if serial:
        if serial not in available:
            raise RuntimeError("指定设备未就绪，请先检查 USB 授权或无线连接。")
    elif len(available) == 1:
        serial = available[0]
    elif not available:
        raise RuntimeError("没有已授权的设备，请使用 devices 查看状态。")
    else:
        raise RuntimeError("有多条可用设备连接，请用 --serial 指定要使用的连接。")
    return [*server, "-s", serial]


def live_components(device):
    result = run([*device, "shell", "cmd", "package", "query-activities", "--brief",
                  "--components", "-a", "android.intent.action.MAIN",
                  "-c", "android.intent.category.LAUNCHER"], timeout=30)
    components = sorted({line.strip() for line in result.splitlines()
                         if COMPONENT.fullmatch(line.strip())})
    if not components:
        raise RuntimeError("设备未返回桌面启动入口。")
    return components


def normalize(component):
    pkg, activity = component.split("/", 1)
    if activity.startswith("."):
        activity = pkg + activity
    return pkg + "/" + activity


def snapshot_components(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return sorted({component.strip() for line in lines
                   for _, separator, component in [line.partition("|")]
                   if separator and COMPONENT.fullmatch(component.strip())
                   and "ResolverActivity" not in component})


def default_apk(config):
    dist = SKILL_ROOT / "dist"
    versioned = dist / f'MomoIcon-{config["version_name"]}.apk'
    if versioned.is_file():
        return versioned
    raise RuntimeError("没有找到当前配置对应的 APK，请先构建或通过 --apk 指定要核对的文件。")


def audit(components, icons_root, apk_path, config):
    icons = collect_icons(icons_root, SKILL_ROOT / "assets/custom_icons")
    with zipfile.ZipFile(apk_path) as z:
        items = ET.fromstring(z.read("assets/appfilter.xml")).findall("item")
        mapping = {normalize(i.attrib["component"].removeprefix("ComponentInfo{").removesuffix("}")):
                   i.attrib["drawable"] for i in items}
        drawables = {Path(name).stem for name in z.namelist()
                     if name.startswith("res/") and name.endswith((".png", ".webp", ".xml"))}
    groups = {}
    for component in components:
        normalized = normalize(component)
        pkg, _ = normalized.split("/", 1)
        groups.setdefault(pkg, set()).add(normalized)
    if not groups:
        raise RuntimeError("没有可核对的启动入口。")
    covered = 0
    missing = []
    for pkg, entries in sorted(groups.items()):
        unmatched = [entry for entry in sorted(entries)
                     if (mapping.get(entry) or mapping.get(pkg + "/")) not in drawables]
        if not unmatched:
            covered += 1
            continue
        alias = config.get("aliases", {}).get(pkg)
        if len(unmatched) != len(entries):
            reason = "部分启动入口缺少有效映射"
        elif pkg in icons or alias in icons:
            reason = "有素材，缺少有效映射"
        else:
            reason = "没有找到对应素材"
        missing.append((pkg, reason, unmatched))
    print(f"APK {apk_path}\n完全覆盖 {covered}/{len(groups)} 个应用，APK 含 {len(items)} 条映射。")
    for pkg, reason, entries in missing:
        print(f"- {pkg}｜{reason}｜{', '.join(entries)}")


def original_icon(device, package, output):
    from PIL import Image

    if not re.fullmatch(r"[A-Za-z][\w]*(?:\.[\w]+)+", package):
        raise RuntimeError("无效的应用包名。")
    _, tools = find_sdk()
    paths = run([*device, "shell", "pm", "path", package], timeout=15).splitlines()
    paths = [p.removeprefix("package:") for p in paths if p.startswith("package:")]
    if not paths:
        raise RuntimeError("手机没有安装这个应用。")
    app_path = next((p for p in paths if p.endswith("/base.apk")), paths[0])
    with tempfile.TemporaryDirectory(prefix="momo-icon-source-") as folder:
        apk_path = Path(folder) / "base.apk"
        run([*device, "pull", app_path, apk_path], timeout=180)
        badging = run([tools / "aapt2", "dump", "badging", apk_path], timeout=30)
        primary = re.findall(r"^launchable-activity: .*? icon='([^']+)'", badging, re.M)
        defaults = re.findall(r"^application-icon-\d+:'([^']+)'", badging, re.M)[::-1]
        with zipfile.ZipFile(apk_path) as apk:
            candidates = [*primary, *defaults]
            if any(name.endswith(".xml") for name in candidates):
                resources = run([tools / "aapt2", "dump", "resources", apk_path], timeout=30)
                for block in re.split(r"\n    resource ", resources):
                    if any(re.search(r"(?<![\w/])" + re.escape(name) + r"(?=[\s\"]|$)", block)
                           for name in candidates if name.endswith(".xml")):
                        candidates.extend(re.findall(r'(?:res|r)/[^\s\"\']+\.(?:png|webp)', block)[::-1])
            for name in dict.fromkeys(candidates):
                if not name.endswith((".png", ".webp")):
                    continue
                try:
                    image = Image.open(io.BytesIO(apk.read(name))).convert("RGBA")
                except (KeyError, OSError):
                    continue
                output.parent.mkdir(parents=True, exist_ok=True)
                image.save(output, format="PNG")
                print(f"{package}｜{output}")
                return
    raise RuntimeError("这个入口未找到可直接导出的位图，请用手机桌面截图核对原标。")


def package_info(device, package):
    data = run([*device, "shell", "dumpsys", "package", package], timeout=15)
    match = re.search(r"\bversionCode=(\d+)", data)
    version = re.search(r"\bversionName=([^\r\n]+)", data)
    return (int(match[1]), version[1]) if match and version else (None, None)


def status(device, package):
    model = run([*device, "shell", "getprop", "ro.product.model"], timeout=15)
    code, version = package_info(device, package)
    active = run([*device, "shell", "settings", "get", "system", "launcher_iconpack"], timeout=15)
    print(f"手机 {model}\n已安装 {package} 版本 {version or '未发现'}")
    if code is not None:
        print(f"版本号 {code}")
    print(f"ColorOS 图标包选择 {active if active != 'null' else '未读取到选择'}")


def install(device, path, backup_dir, package):
    _, build_tools = find_sdk()
    run([build_tools / "apksigner", "verify", path], timeout=30)
    badging = run([build_tools / "aapt2", "dump", "badging", path], timeout=30)
    match = re.search(r"^package: name='([^']+)' versionCode='(\d+)' ", badging, re.M)
    if not match or match[1] != package:
        raise RuntimeError("待安装 APK 的包名与项目配置不符。")
    code = int(match[2])
    installed, _ = package_info(device, package)
    if installed is not None:
        if code < installed:
            raise RuntimeError("APK 版本低于手机已安装版本。")
        paths = run([*device, "shell", "pm", "path", package], timeout=15).splitlines()
        if len(paths) != 1 or not paths[0].startswith("package:"):
            raise RuntimeError("无法为当前安装建立单 APK 备份。")
        backup_dir.mkdir(parents=True, exist_ok=True)
        remote = paths[0].removeprefix("package:")
        digest = run([*device, "shell", "sha256sum", remote], timeout=30).split()[0]
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise RuntimeError("无法核对已安装 APK 的备份。")
        backup = backup_dir / f"{package}-{installed}-{digest[:12]}.apk"
        if not backup.exists():
            temporary = backup.with_suffix(".apk.partial")
            run([*device, "pull", remote, temporary], timeout=120)
            run([build_tools / "apksigner", "verify", temporary], timeout=30)
            if hashlib.sha256(temporary.read_bytes()).hexdigest() != digest:
                raise RuntimeError("设备 APK 与备份内容不一致。")
            temporary.replace(backup)
        elif hashlib.sha256(backup.read_bytes()).hexdigest() != digest:
            raise RuntimeError("已有备份与设备 APK 不一致。")
        print(f"旧版备份 {backup}")
    result = run([*device, "install", "-r", path], timeout=180)
    if package_info(device, package)[0] != code or "Success" not in result:
        raise RuntimeError("未能确认设备已安装本次 APK。")
    status(device, package)


def capture_png(device, path):
    from PIL import Image
    raw = subprocess.run([*device, "exec-out", "screencap", "-p"], check=True,
                         capture_output=True, timeout=30).stdout
    start = raw.find(b"\x89PNG\r\n\x1a\n")
    if start < 0:
        raise RuntimeError("设备未返回 PNG 截图。")
    image = Image.open(io.BytesIO(raw[start:]))
    image.thumbnail((720, 720))
    image.save(path)
    print(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial", default=os.environ.get("ANDROID_SERIAL"))
    ap.add_argument("--adb-port", type=int)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("devices")
    sub.add_parser("discover")
    pairing = sub.add_parser("pair")
    pairing.add_argument("address")
    pairing.add_argument("legacy_code", nargs="?", help=argparse.SUPPRESS)
    sub.add_parser("connect").add_argument("address")
    sub.add_parser("status")
    original = sub.add_parser("original")
    original.add_argument("package")
    original.add_argument("--out", type=Path, required=True)
    activities = sub.add_parser("activities")
    activities.add_argument("--out", type=Path, default=SKILL_ROOT / "device_activities.txt")
    check = sub.add_parser("audit")
    source = check.add_mutually_exclusive_group()
    source.add_argument("--live", action="store_true")
    source.add_argument("--activities", type=Path)
    check.add_argument("--icons-root", type=Path, default=SKILL_ROOT / "SOSicon")
    check.add_argument("--apk", type=Path)
    check.add_argument("--third-party-only", action="store_true")
    deployment = sub.add_parser("install")
    deployment.add_argument("--apk", type=Path, required=True)
    deployment.add_argument("--backup-dir", type=Path, default=SKILL_ROOT / ".build/device-backups")
    sub.add_parser("capture").add_argument("--out", type=Path, default=SKILL_ROOT / "screen.png")
    sub.add_parser("logs")
    args = ap.parse_args()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    server = [adb()]
    if args.adb_port:
        server.extend(("-P", str(args.adb_port)))
    command = args.command
    if command == "devices":
        print(run([*server, "devices", "-l"], timeout=15))
    elif command == "discover":
        print(run([*server, "mdns", "services"], timeout=15))
    elif command == "pair":
        code = args.legacy_code or (getpass.getpass("配对码：") if sys.stdin.isatty() else sys.stdin.readline().strip())
        if not re.fullmatch(r"\d{6}", code):
            raise RuntimeError("配对码应为六位数字。")
        try:
            result = run([*server, "pair", args.address], input=code + "\n", timeout=20)
        except RuntimeError as error:
            raise RuntimeError(str(error).replace(code, "[已隐藏]")) from None
        print(result.replace(code, "[已隐藏]"))
    elif command == "connect":
        print(run([*server, "connect", args.address], timeout=15))
        select_device(server, args.address)
    elif command == "audit":
        device = select_device(server, args.serial) if args.live or args.third_party_only else None
        components = live_components(device) if args.live else snapshot_components(
            args.activities or SKILL_ROOT / "device_activities.txt")
        if args.third_party_only:
            listing = run([*device, "shell", "pm", "list", "packages", "-3"], timeout=15)
            packages = {line.removeprefix("package:") for line in listing.splitlines()}
            components = [c for c in components if c.split("/", 1)[0] in packages]
        audit(components, args.icons_root, args.apk or default_apk(config), config)
    else:
        device = select_device(server, args.serial)
        if command == "activities":
            components = live_components(device)
            args.out.write_text("".join(f"{c.split('/', 1)[0]}|{c}\n" for c in components), encoding="utf-8")
            print(f"{args.out}｜{len(components)} 个启动入口")
        elif command == "original":
            original_icon(device, args.package, args.out)
        elif command == "status":
            status(device, config["package_name"])
        elif command == "install":
            install(device, args.apk, args.backup_dir, config["package_name"])
        elif command == "capture":
            capture_png(device, args.out)
        elif command == "logs":
            result = run([*device, "logcat", "-d", "-v", "time"], timeout=30)
            keys = ("OplusIconPackUtil", "OplusUXIconLoader", "loadResourcesFromXmlParser", "iconPackName:")
            print("\n".join([line for line in result.splitlines() if any(k in line for k in keys)][-60:]))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, zipfile.BadZipFile,
            ET.ParseError, subprocess.SubprocessError) as error:
        print(f"检查失败：{error}", file=sys.stderr)
        sys.exit(1)
