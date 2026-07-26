import warnings
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

Image.MAX_IMAGE_PIXELS = 40_000_000
MAX_DIMENSIONS = (1600, 1600)
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF"}
OUTPUT_FORMATS = {
    "webp": ("converted.webp", "image/webp"),
    "png": ("converted.png", "image/png"),
    "jpeg": ("converted.jpg", "image/jpeg"),
    "gif": ("converted.gif", "image/gif"),
    "bmp": ("converted.bmp", "image/bmp"),
    "tiff": ("converted.tiff", "image/tiff"),
    "pdf": ("converted.pdf", "application/pdf"),
}


def _flatten_transparency(image: Image.Image) -> Image.Image:
    if "A" in image.getbands():
        flattened = Image.new("RGB", image.size, "white")
        flattened.paste(image, mask=image.getchannel("A"))
        return flattened
    return image.convert("RGB")


def process_image(
    source: Path,
    output_dir: Path,
    _original_name: str,
    target_format: str = "webp",
) -> tuple[Path, str, str, dict]:
    if target_format not in OUTPUT_FORMATS:
        raise ValueError("Unsupported image output format")
    filename, content_type = OUTPUT_FORMATS[target_format]
    output = output_dir / filename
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
                if target_format == "webp":
                    if image.mode not in {"RGB", "RGBA"}:
                        image = image.convert("RGBA" if "transparency" in image.info else "RGB")
                    image.save(output, "WEBP", quality=84, method=6)
                elif target_format == "png":
                    if image.mode not in {"RGB", "RGBA"}:
                        image = image.convert("RGBA" if "transparency" in image.info else "RGB")
                    image.save(output, "PNG", optimize=True)
                elif target_format == "jpeg":
                    image = _flatten_transparency(image)
                    image.save(output, "JPEG", quality=88, optimize=True, progressive=True)
                elif target_format == "gif":
                    image = _flatten_transparency(image).convert(
                        "P", palette=Image.Palette.ADAPTIVE
                    )
                    image.save(output, "GIF", optimize=True)
                elif target_format == "bmp":
                    image = _flatten_transparency(image)
                    image.save(output, "BMP")
                elif target_format == "tiff":
                    if image.mode not in {"RGB", "RGBA"}:
                        image = image.convert("RGBA" if "transparency" in image.info else "RGB")
                    image.save(output, "TIFF", compression="tiff_deflate")
                else:
                    image = _flatten_transparency(image)
                    image.save(output, "PDF", resolution=144.0)
                output_size = list(image.size)
    except (Image.DecompressionBombError, Image.DecompressionBombWarning, UnidentifiedImageError) as exc:
        raise ValueError("Invalid or unsafe image") from exc
    return (
        output,
        filename,
        content_type,
        {
            "source_format": original_format,
            "target_format": target_format,
            "source_dimensions": original_size,
            "output_dimensions": output_size,
            "max_dimensions": list(MAX_DIMENSIONS),
        },
    )
