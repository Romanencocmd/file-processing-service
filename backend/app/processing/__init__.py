from dataclasses import dataclass
from pathlib import Path

from .csv_processor import process_csv
from .document_processor import process_document
from .image_processor import process_image
from .json_processor import process_json
from .pdf_processor import process_pdf
from .spreadsheet_processor import process_spreadsheet
from .text_processor import process_text


class ProcessingError(ValueError):
    """A safe validation error that may be shown to the file owner."""


TARGET_FORMATS = {
    "image": ("webp", "png", "jpeg", "gif", "bmp", "tiff", "pdf"),
    "pdf": ("pdf", "txt", "docx"),
    "csv": ("csv", "json", "xlsx"),
    "json": ("json", "csv", "xlsx", "txt"),
    "spreadsheet": ("xlsx", "csv", "json"),
    "text": ("txt", "pdf", "docx"),
    "document": ("txt", "pdf", "docx"),
}
DEFAULT_TARGET_FORMATS = {
    "image": "webp",
    "pdf": "pdf",
    "csv": "csv",
    "json": "json",
    "spreadsheet": "xlsx",
    "text": "txt",
    "document": "txt",
}


def normalize_target_format(kind: str, target_format: str | None) -> str:
    available = TARGET_FORMATS.get(kind)
    if available is None:
        raise ProcessingError("This file type is not supported")
    candidate = (target_format or "auto").strip().lower()
    candidate = {"jpg": "jpeg", "text": "txt"}.get(candidate, candidate)
    if candidate == "auto":
        return DEFAULT_TARGET_FORMATS[kind]
    if candidate not in available:
        choices = ", ".join(item.upper() for item in available)
        raise ProcessingError(f"{kind.title()} files can be converted to: {choices}")
    return candidate


@dataclass(frozen=True)
class ProcessedArtifact:
    path: Path
    filename: str
    content_type: str
    metadata: dict


def process_file(
    kind: str,
    source: Path,
    output_dir: Path,
    original_name: str,
    target_format: str | None = None,
) -> ProcessedArtifact:
    processors = {
        "image": process_image,
        "pdf": process_pdf,
        "csv": process_csv,
        "json": process_json,
        "spreadsheet": process_spreadsheet,
        "text": process_text,
        "document": process_document,
    }
    processor = processors.get(kind)
    if processor is None:
        raise ProcessingError("This file type is not supported")
    normalized_target = normalize_target_format(kind, target_format)
    try:
        path, filename, content_type, metadata = processor(
            source, output_dir, original_name, normalized_target
        )
    except ProcessingError:
        raise
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise ProcessingError(f"The {kind} file is invalid or could not be processed") from exc
    return ProcessedArtifact(path, filename, content_type, metadata)


__all__ = [
    "DEFAULT_TARGET_FORMATS",
    "ProcessedArtifact",
    "ProcessingError",
    "TARGET_FORMATS",
    "normalize_target_format",
    "process_file",
]
