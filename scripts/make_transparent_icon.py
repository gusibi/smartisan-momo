#!/usr/bin/env python3
"""Cut the outer white margin off a generated Android app icon using a rounded-square
alpha mask, and export a 192x192 transparent PNG ready for assets/custom_icons/.

Generated icons usually have a light background around the rounded tile; Android
applies its own circular/squircle mask on top, so that outer margin shows up as a
white halo. This script removes it while keeping the ceramic tile itself intact.

Example:
  python3 scripts/make_transparent_icon.py generated.png assets/custom_icons/com.eztoolab.daylogue.png
  python3 scripts/make_transparent_icon.py generated.png out.png --box 4,3,508,507 --radius 95
"""

import argparse
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--box", default="0.008,0.006,0.992,0.990",
                    help="rounded tile bounds in 0..1 fractions, or absolute px as x1,y1,x2,y2")
    ap.add_argument("--radius", type=float, default=0.185,
                    help="corner radius as fraction of image width, or absolute px > 1")
    ap.add_argument("--preserve-alpha", action="store_true",
                    help="preserve a transparent icon's silhouette and center it without a mask")
    ap.add_argument("--size", type=int, default=192)
    ap.add_argument("--preview", help="optional dark-background preview output")
    args = ap.parse_args()

    im = Image.open(args.src).convert("RGBA")
    if args.size < 1:
        ap.error("--size must be positive")
    if args.preserve_alpha:
        alpha = im.getchannel("A")
        solid = alpha.point(lambda value: 255 if value > 110 else 0).getbbox()
        if solid is None or alpha.getextrema()[0] == 255:
            ap.error("--preserve-alpha requires a visible icon with a transparent background")
        content = im.crop(solid)
        extent = max(1, round(args.size * 156 / 192))
        content = ImageOps.contain(content, (extent, extent), Image.Resampling.LANCZOS)
        final = Image.new("RGBA", (args.size, args.size))
        final.alpha_composite(content, ((args.size - content.width) // 2,
                                        (args.size - content.height) // 2))
    else:
        w, h = im.size
        vals = [float(v) for v in args.box.split(",")]
        if all(0 <= v <= 1 for v in vals):
            box = tuple(v * (w if i % 2 == 0 else h) for i, v in enumerate(vals))
        else:
            box = tuple(vals)
        rad = args.radius * w if args.radius <= 1 else args.radius

        work = im.resize((1024, 1024), Image.Resampling.LANCZOS)
        scale = 1024.0 / w
        mask = Image.new("L", (1024, 1024), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            tuple(v * scale for v in box), radius=rad * scale, fill=255)
        work.putalpha(mask)
        final = work.resize((args.size, args.size), Image.Resampling.LANCZOS)
    Path(args.dst).parent.mkdir(parents=True, exist_ok=True)
    final.save(args.dst)
    print("saved", args.dst, final.size,
          "corner alpha:", final.getpixel((0, 0))[3],
          "center alpha:", final.getpixel((args.size // 2, args.size // 2))[3])

    if args.preview:
        pv = final.resize((384, 384), Image.Resampling.LANCZOS)
        bg = Image.new("RGBA", pv.size, (40, 40, 44, 255))
        bg.alpha_composite(pv)
        bg.convert("RGB").save(args.preview)
        print("preview", args.preview)


if __name__ == "__main__":
    main()
