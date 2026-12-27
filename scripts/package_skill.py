#!/usr/bin/env python3
"""Export an independent MomoIcon Skill folder in a ZIP archive."""

import argparse
import json
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent
FILES = (
    "SKILL.md",
    "README.md",
    ".gitignore",
    "agents/openai.yaml",
    "assets/momoicon_logo_transparent.png",
    "references/coloros-internals.md",
    "references/troubleshooting.md",
    "references/prune-candidates.txt",
    "scripts/build_iconpack.py",
    "scripts/device_audit.py",
    "scripts/make_transparent_icon.py",
    "scripts/package_skill.py",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist/momo-icon-skill.zip")
    args = parser.parse_args()
    files = [ROOT / file for file in FILES]
    for folder in (ROOT / "SOSicon", ROOT / "assets/custom_icons"):
        files.extend(sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".png"))
    config = json.loads((ROOT / "config/mappings.json").read_text(encoding="utf-8"))
    config.update(app_name="MomoIcon 自定义版", package_name="com.momoicon.custompack",
                  version_name="1.0", version_code=1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temporary:
        archive = Path(temporary) / "momo-icon.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED) as z:
            for file in files:
                if not file.resolve().is_relative_to(ROOT):
                    raise ValueError(f"文件不在项目目录内：{file}")
                z.write(file, "momo-icon/" + file.relative_to(ROOT).as_posix())
            z.writestr("momo-icon/config/mappings.json",
                       json.dumps(config, ensure_ascii=False, indent=2) + "\n")
        with ZipFile(archive) as z:
            bad_entry = z.testzip()
            if bad_entry:
                raise RuntimeError(f"压缩包校验失败：{bad_entry}")
            print(f"{len(z.namelist())} 个文件")
        archive.replace(args.out)
    print(args.out)


if __name__ == "__main__":
    main()
