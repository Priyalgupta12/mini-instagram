#!/usr/bin/env python3
"""Resize and compress photos into optimized JPEG, PNG, or WebP files."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ImageOps, UnidentifiedImageError
except ImportError:  # Give a useful CLI error instead of failing at import time.
    Image = None
    ImageOps = None
    UnidentifiedImageError = OSError

SUPPORTED_INPUTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
SUPPORTED_OUTPUTS = {".jpg", ".jpeg", ".png", ".webp"}


def process_image(source: Path, destination: Path, size: tuple[int, int], quality: int) -> dict[str, Any]:
    if Image is None:
        raise RuntimeError("Pillow is required. Install it with: python3 -m pip install -r requirements.txt")
    source = source.expanduser().resolve()
    destination = destination.expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Image not found: {source}")
    if destination.suffix.lower() not in SUPPORTED_OUTPUTS:
        raise ValueError("Output file must end in .jpg, .jpeg, .png, or .webp")

    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(source) as opened:
            if getattr(opened, "is_animated", False):
                opened.seek(0)
            image = ImageOps.exif_transpose(opened)
            image.thumbnail(size, Image.Resampling.LANCZOS)
            suffix = destination.suffix.lower()
            if suffix in {".jpg", ".jpeg"}:
                image.convert("RGB").save(destination, "JPEG", quality=quality, optimize=True, progressive=True)
            elif suffix == ".webp":
                image.save(destination, "WEBP", quality=quality, method=6)
            else:
                image.save(destination, "PNG", optimize=True)
    except (UnidentifiedImageError, OSError) as error:
        raise ValueError(f"Cannot decode image {source}: {error}") from error

    return {
        "source": str(source), "destination": str(destination),
        "width": image.width, "height": image.height,
        "source_bytes": source.stat().st_size, "output_bytes": destination.stat().st_size,
    }


def process_directory(source: Path, output: Path, size: tuple[int, int], quality: int) -> list[dict[str, Any]]:
    if not source.is_dir():
        raise NotADirectoryError(f"Not a directory: {source}")
    output = output.resolve()
    results = []
    for path in sorted(source.iterdir()):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_INPUTS:
            continue
        if output == source.resolve() or output in path.resolve().parents:
            # Avoid reading files created by an earlier run when output is nested.
            if path.resolve().is_relative_to(output):
                continue
        destination = output / f"{path.stem}-optimized.webp"
        try:
            results.append(process_image(path, destination, size, quality))
        except (OSError, ValueError) as error:
            print(f"Skipped {path.name}: {error}", file=sys.stderr)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Optimize photos for Mini Instagram")
    parser.add_argument("source", type=Path, help="source image or directory")
    parser.add_argument("--output", "-o", type=Path, help="destination file or directory")
    parser.add_argument("--width", type=int, default=1080, help="maximum output width")
    parser.add_argument("--height", type=int, default=1080, help="maximum output height")
    parser.add_argument("--quality", type=int, default=82, help="JPEG/WebP quality from 1 to 100")
    args = parser.parse_args()
    if args.width < 1 or args.height < 1:
        parser.error("width and height must be positive")
    if not 1 <= args.quality <= 100:
        parser.error("quality must be between 1 and 100")

    size = (args.width, args.height)
    try:
        if args.source.is_dir():
            output = args.output or args.source / "optimized"
            results = process_directory(args.source, output, size, args.quality)
            print(f"Optimized {len(results)} image(s) into {output.resolve()}")
            total_in = sum(item["source_bytes"] for item in results)
            total_out = sum(item["output_bytes"] for item in results)
            if total_in:
                print(f"Total size: {total_in:,} → {total_out:,} bytes ({100 * (1 - total_out / total_in):.1f}% smaller)")
        else:
            default_output = args.source.with_name(f"{args.source.stem}-optimized.webp")
            result = process_image(args.source, args.output or default_output, size, args.quality)
            print(f"Optimized {result['source_bytes']:,} → {result['output_bytes']:,} bytes at {result['destination']}")
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
