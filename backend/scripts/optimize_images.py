from __future__ import annotations

import argparse
import random
from pathlib import Path

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = None
    ImageOps = None


def process_image(source: Path, destination: Path, size: tuple[int, int], quality: int) -> dict:
    if Image is None:
        raise RuntimeError("Pillow is required. Install it with: pip install Pillow")

    source = source.resolve()
    destination = destination.resolve()
    if not source.is_file():
        raise FileLookupError(f"Image not found: {source}")

    with Image.open(source) as image:
        if getattr(image, "is_animated", False):
            image.seek(0)
        image = ImageOps.exif_transpose(image)
        image = ImageOps.fit(image, size, method=Image.Resampling.LANCZOS)

        destination.parent.mkdir(parents=True, exist_ok=True)
        destination_suffix = destination.suffix.lower()
        if destination_suffix in {".jpg", ".jpeg"}:
            image = image.convert("RGB")
            image.save(destination, "JPEG", quality=quality, optimize=True, progressive=True)
        elif destination_suffix == ".webp":
            image.save(destination, "WEBP", quality=quality, method=6)
        elif destination_suffix == ".png":
            image.save(destination, "PNG", optimize=True)
        else:
            raise ValueError("Output format must be .jpg, .png, or .webp")

    return {
        "source": str(source),
        "destination": str(destination),
        "width": size[0],
        "height": size[1],
        "bytes": destination.stat().st_size,
    }


def process_directory(directory: Path, output_directory: Path, size: tuple[int, int], quality: int) -> list[dict]:
    supported = {".jpg", ".jpeg", ".png", ".webp"}
    results = []
    for source in sorted(directory.iterdir() if directory.is_dir() else []):
        if source.is_file() and source.suffix.lower() in supported:
            destination = output_directory / f"{source.stem}-{size[0]}x{size[1]}{source.suffix.lower()}"
            results.append(process_image(source, destination, size, quality))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Optimize images for Mini Instagram")
    parser.add_argument("source", type=Path, help="image file or directory")
    parser.add_argument("--output", "-o", type=Path, help="output file or directory")
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--quality", type=int, default=82)
    args = parser.parse_args()

    if args.width < 1 or args.height < 1:
        parser.error("width and height must be positive")
    if not 1 <= args.quality <= 100:
        parser.error("quality must be between 1 and 100")

    size = (args.width, args.height)
    source: Path = args.source

    try:
        if source.is_dir():
            output = args.output or (source / "optimized")
            results = process_directory(source, output, size, args.quality)
            print(f"Optimized {len(results)} image(s) into {output.resolve()}")
        else:
            output = args.output or source.with_name(f"{source.stem}-{size[0]}x{size[1]}{source.suffix.lower()}")
            result = process_image(source, output, size, args.quality)
            print(f"Optimized {result['bytes']} bytes into {result['destination']}")
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main":
    raise SystemExit(main())
