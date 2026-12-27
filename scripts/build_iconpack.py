#!/usr/bin/env python3
"""Build a signed ColorOS-compatible icon pack APK from a directory of PNGs.

Key facts encoded here (verified by decompiling ColorOS 16 oplus-framework.jar):
- ColorOS reads assets/appfilter.xml (hard cap: 4000 <item> entries)
  plus R.array.theme_iconpack / R.array.icon_pack string arrays.
- Drawable names are package names with '.' replaced by '_' (lowercase).
- Best match uses ComponentInfo{package/launcherActivity}; fallback is
  ComponentInfo{package/}.
- Any icon PNG whose filename is a full component name (e.g.
  com.google.android.apps.photos.home.HomeActivity.png) needs an explicit
  entry in config/mappings.json -> component_icons.
"""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = SKILL_ROOT / "config" / "mappings.json"
DEFAULT_LOGO = SKILL_ROOT / "assets" / "momoicon_logo_transparent.png"
DEFAULT_CUSTOM = SKILL_ROOT / "assets" / "custom_icons"
DEFAULT_KEYSTORE = SKILL_ROOT / "assets" / "momoicon.jks"
DEFAULT_OUT = SKILL_ROOT / "dist" / "MomoIcon.apk"
PKG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")
MAX_APPFILTER_ITEMS = 4000
KEY_ALIAS = "sosicon"


def run(cmd, **kw):
    print("+", " ".join(str(x) for x in cmd), flush=True)
    subprocess.run([str(x) for x in cmd], check=True, **kw)


def find_sdk():
    for candidate in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
                      os.path.expanduser("~/Library/Android/sdk")):
        if candidate and os.path.isdir(candidate):
            sdk = Path(candidate)
            bt_dir = sdk / "build-tools"
            if bt_dir.is_dir():
                versions = sorted((p for p in bt_dir.iterdir() if p.is_dir()),
                                  key=lambda p: [int(x) if x.isdigit() else 0 for x in p.name.split(".")],
                                  reverse=True)
                if versions:
                    return sdk, versions[0]
    raise RuntimeError("Android SDK build-tools not found; set ANDROID_HOME")


def find_javac():
    for c in ("/opt/homebrew/opt/openjdk@17/bin/javac", "/usr/bin/javac"):
        if os.path.isfile(c):
            return c
    try:
        java_home = subprocess.check_output(["/usr/libexec/java_home"]).decode().strip()
        return os.path.join(java_home, "bin", "javac")
    except Exception as exc:
        raise RuntimeError("javac not found; install OpenJDK 17") from exc


def resize_png(src, dst, px):
    if shutil.which("sips"):
        subprocess.run(["sips", "-z", str(px), str(px), str(src), "--out", str(dst)],
                       check=True, stdout=subprocess.DEVNULL)
    else:
        from PIL import Image
        Image.open(src).resize((px, px), Image.Resampling.LANCZOS).save(dst)


def collect_icons(icons_root, custom_dir):
    """Collect {package: path}; ROOT/dynamic_icons fills gaps, custom_icons overrides."""
    items = {}
    sources = [Path(icons_root)]
    dyn = Path(icons_root) / "dynamic_icons"
    if dyn.is_dir():
        sources.append(dyn)
    for src in sources:
        for f in sorted(src.iterdir()):
            if f.is_file() and f.suffix.lower() == ".png" and PKG_RE.fullmatch(f.stem):
                items.setdefault(f.stem, f)
    if custom_dir and Path(custom_dir).is_dir():
        for f in sorted(Path(custom_dir).iterdir()):
            if f.is_file() and f.suffix.lower() == ".png" and PKG_RE.fullmatch(f.stem):
                items[f.stem] = f  # highest priority
    return items


def load_activities(path):
    out = {}
    if not path or not Path(path).is_file():
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if "|" not in line:
            continue
        pkg, comp = line.strip().split("|", 1)
        if comp == "No activity found" or "/" not in comp or "ResolverActivity" in comp:
            continue
        out[pkg] = comp
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--icons-root", default=str(SKILL_ROOT / "SOSicon"))
    ap.add_argument("--custom-icons", default=str(DEFAULT_CUSTOM))
    ap.add_argument("--activities", default=str(SKILL_ROOT / "device_activities.txt"))
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--logo", default=str(DEFAULT_LOGO))
    ap.add_argument("--keystore", default=str(DEFAULT_KEYSTORE))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--work", default=str(SKILL_ROOT / ".build"))
    ap.add_argument("--version-code", type=int)
    ap.add_argument("--version-name")
    ap.add_argument("--install", action="store_true", help="adb install -r the built APK")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    pkg_name = cfg["package_name"]
    app_name = cfg["app_name"]
    version_code = args.version_code or cfg["version_code"]
    version_name = args.version_name or cfg["version_name"]
    aliases = cfg.get("aliases", {})
    component_icons = cfg.get("component_icons", {})
    prune = set(cfg.get("prune_packages", []))

    sdk, bt = find_sdk()
    aapt2, zipalign, apksigner = (bt / x for x in ("aapt2", "zipalign", "apksigner"))
    d8 = bt / "d8"
    android_jar = sdk / "platforms" / "android-34" / "android.jar"
    javac = find_javac()

    items_map = collect_icons(args.icons_root, args.custom_icons)
    base_count = len(items_map)
    added = 0
    for alias, src in aliases.items():
        if src in items_map and alias not in items_map:
            items_map[alias] = items_map[src]
            added += 1
    # Prune obsolete package mappings (PNG sources stay available for aliases/component_icons)
    exact_names = {src.lower().replace(".", "_")
                   for src in component_icons.values() if src in items_map}
    items = []
    kept_names = set()
    dup_skipped = 0
    pruning = 0
    for pkg, path in sorted(items_map.items()):
        if pkg in prune:
            pruning += 1
            continue
        name = pkg.lower().replace(".", "_")
        if name in kept_names or name in exact_names:
            dup_skipped += 1  # duplicate drawable: exact component mapping takes precedence
            continue
        kept_names.add(name)
        items.append((pkg, path))
    activities = load_activities(args.activities)

    # Compute appfilter item count up front to respect the ColorOS 4000-item cap
    comp_count = sum(1 for src in component_icons.values() if src in items_map)
    total_items = len(items) + comp_count
    if total_items > MAX_APPFILTER_ITEMS:
        raise SystemExit("ERROR: %d appfilter items exceed ColorOS cap %d. "
                         "Remove aliases or trim the icon set." % (total_items, MAX_APPFILTER_ITEMS))

    print("icons: %d (base %d + aliases %d - pruned %d - dup %d), component mappings: %d, "
          "exact activities: %d, appfilter items: %d"
          % (len(items), base_count, added, pruning, dup_skipped, comp_count,
             len(activities), total_items), flush=True)

    work = Path(args.work)
    res = work / "res"
    dr = res / "drawable-xxxhdpi"
    vals = res / "values"
    xml = res / "xml"
    src_dir = work / "src" / pkg_name.replace(".", "/")
    assets = work / "assets"
    for d in (dr, vals, xml, src_dir, assets):
        d.mkdir(parents=True, exist_ok=True)
    for stale in dr.glob("*.png"):  # keep build reproducible after pruning
        stale.unlink()

    for den, px in {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}.items():
        mip = res / ("mipmap-" + den)
        mip.mkdir(parents=True, exist_ok=True)
        resize_png(args.logo, mip / "ic_launcher.png", px)

    appfilter = ['<?xml version="1.0" encoding="utf-8"?>', "<resources>"]
    drawable_list = ['<?xml version="1.0" encoding="utf-8"?>', "<resources>"]
    coloros_array = []
    for pkg, path in items:
        name = pkg.lower().replace(".", "_")
        shutil.copy2(path, dr / (name + ".png"))
        comp = activities.get(pkg, pkg + "/")
        appfilter.append('    <item component="ComponentInfo{%s}" drawable="%s" />' % (comp, name))
        drawable_list.append('    <item drawable="%s" />' % name)
        coloros_array.append(name)
    for comp, src_pkg in component_icons.items():
        if src_pkg in items_map:
            name = src_pkg.lower().replace(".", "_")
            if not (dr / (name + ".png")).is_file():
                shutil.copy2(items_map[src_pkg], dr / (name + ".png"))
                drawable_list.append('    <item drawable="%s" />' % name)
                coloros_array.append(name)
            appfilter.append('    <item component="ComponentInfo{%s}" drawable="%s" />' % (comp, name))
    appfilter.append("</resources>")
    drawable_list.append("</resources>")
    af_text = "\n".join(appfilter) + "\n"

    (vals / "arrays.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        + "".join('    <string-array name="%s">\n' % n
                  + "".join('        <item>%s</item>\n' % s for s in coloros_array)
                  + '    </string-array>\n' for n in ("theme_iconpack", "icon_pack"))
        + '</resources>\n', encoding="utf-8")
    (xml / "appfilter.xml").write_text(af_text, encoding="utf-8")
    (assets / "appfilter.xml").write_text(af_text, encoding="utf-8")
    (xml / "drawable.xml").write_text("\n".join(drawable_list) + "\n", encoding="utf-8")
    (vals / "strings.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
        '    <string name="app_name">%s</string>\n</resources>\n' % app_name, encoding="utf-8")

    manifest = work / "AndroidManifest.xml"
    manifest.write_text('''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="%s"
    android:versionCode="%d" android:versionName="%s">
    <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="34" />
    <application android:label="@string/app_name" android:icon="@mipmap/ic_launcher" android:allowBackup="false">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="org.adw.ActivityStarter.THEMES" />
                <action android:name="org.adw.launcher.THEMES" />
                <action android:name="com.novalauncher.THEME" />
                <action android:name="com.gau.go.launcherex.theme" />
                <action android:name="com.oplus.fancyicon" />
                <category android:name="android.intent.category.DEFAULT" />
            </intent-filter>
        </activity>
    </application>
</manifest>
''' % (pkg_name, version_code, version_name), encoding="utf-8")
    (src_dir / "MainActivity.java").write_text('''package %s;
import android.app.Activity;
import android.os.Bundle;
public class MainActivity extends Activity {
    protected void onCreate(Bundle b) { super.onCreate(b); finish(); }
}
''' % pkg_name, encoding="utf-8")

    compiled = work / "compiled.flata"
    run([aapt2, "compile", "--dir", res, "-o", compiled])
    unsigned = work / "unsigned.apk"
    run([aapt2, "link", "-o", unsigned, "-I", android_jar,
         "--manifest", manifest, "-R", compiled, "-A", assets, "--auto-add-overlay"])

    classes = work / "classes"
    classes.mkdir(parents=True, exist_ok=True)
    run([javac, "-source", "8", "-target", "8", "-cp", android_jar,
         "-d", classes, src_dir / "MainActivity.java"])
    dexout = work / "dex"
    dexout.mkdir(parents=True, exist_ok=True)
    run([d8, "--min-api", "24", "--output", dexout,
         classes / pkg_name.replace(".", "/") / "MainActivity.class"])
    with zipfile.ZipFile(unsigned, "a", zipfile.ZIP_DEFLATED) as z:
        z.write(dexout / "classes.dex", "classes.dex")

    aligned = work / "aligned.apk"
    run([zipalign, "-p", "-f", "4", unsigned, aligned])

    keystore = Path(args.keystore)
    signing_env = os.environ.copy()
    password_file = keystore.with_suffix(keystore.suffix + ".password")
    if not signing_env.get("MOMOICON_KEY_PASSWORD"):
        if not password_file.is_file():
            if keystore.exists():
                raise RuntimeError("已有签名密钥需要设置 MOMOICON_KEY_PASSWORD。")
            keystore.parent.mkdir(parents=True, exist_ok=True)
            with os.fdopen(os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                           "w", encoding="utf-8") as f:
                f.write(secrets.token_urlsafe(32) + "\n")
        signing_env["MOMOICON_KEY_PASSWORD"] = password_file.read_text(encoding="utf-8").strip()
    key_alias = signing_env.get("MOMOICON_KEY_ALIAS", KEY_ALIAS)
    if not keystore.is_file():
        run(["keytool", "-genkeypair", "-keystore", keystore, "-alias", key_alias,
             "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
             "-storepass:env", "MOMOICON_KEY_PASSWORD",
             "-keypass:env", "MOMOICON_KEY_PASSWORD",
             "-dname", "CN=SOSicon,OU=Personal,O=Personal,C=CN"], env=signing_env)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    run([apksigner, "sign", "--ks", keystore, "--ks-key-alias", key_alias,
         "--ks-pass", "env:MOMOICON_KEY_PASSWORD", "--key-pass", "env:MOMOICON_KEY_PASSWORD",
         "--out", out, aligned], env=signing_env)
    run([apksigner, "verify", "--print-certs", out])
    print("DONE:", out, round(out.stat().st_size / 1048576, 1), "MB", flush=True)

    if args.install:
        adb = bt.parent / "platform-tools" / "adb"
        if not adb.is_file():
            adb = "adb"
        run([adb, "install", "-r", out])


if __name__ == "__main__":
    main()
