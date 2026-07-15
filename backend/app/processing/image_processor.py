import warnings
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

Image.MAX_IMAGE_PIXELS = 40_000_000
MAX_DIMENSIONS = (1600, 1600)
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def process_image(source: Path, output_dir: Path, _original_name: str) -> tuple[Path, str, str, dict]:
    output = output_dir / "resized.webp"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(source) as probe:
                if probe.format not in ALLOWED_FORMATS:
                    raise ValueError("Unsupported image encoding")
                probe.verify()
            with Image.open(source) as image:
                original_format = image.format or "unknown"
                original_size = list(image.size)
                image = ImageOps.exif_transpose(image)
                image.thumbnail(MAX_DIMENSIONS, Image.Resampling.LANCZOS)
                if image.mode not in {"RGB", "RGBA"}:
                    image = image.convert("RGBA" if "transparency" in image.info else "RGB")
                image.save(output, "WEBP", quality=84, method=6)
                output_size = list(image.size)
    except (Image.DecompressionBombError, Image.DecompressionBombWarning, UnidentifiedImageError) as exc:
        raise ValueError("Invalid or unsafe image") from exc
    return (
        output,
        "resized.webp",
        "image/webp",
        {
            "source_format": original_format,
            "source_dimensions": original_size,
            "output_dimensions": output_size,
            "max_dimensions": list(MAX_DIMENSIONS),
        },
    )
