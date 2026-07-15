from dataclasses import dataclass
from pathlib import Path

from .csv_processor import process_csv
from .image_processor import process_image
from .pdf_processor import process_pdf


class ProcessingError(ValueError):
    """A safe validation error that may be shown to the file owner."""


@dataclass(frozen=True)
class ProcessedArtifact:
    path: Path
    filename: str
    content_type: str
    metadata: dict


def process_file(kind: str, source: Path, output_dir: Path, original_name: str) -> ProcessedArtifact:
    processors = {
        "image": process_image,
        "pdf": process_pdf,
        "csv": process_csv,
    }
    processor = processors.get(kind)
    if processor is None:
        raise ProcessingError("This file type is not supported")
    try:
        path, filename, content_type, metadata = processor(source, output_dir, original_name)
    except ProcessingError:
        raise
    except (OSError, UnicodeError, ValueError) as exc:
        raise ProcessingError(f"The {kind} file is invalid or could not be processed") from exc
    return ProcessedArtifact(path, filename, content_type, metadata)


__all__ = ["ProcessedArtifact", "ProcessingError", "process_file"]
