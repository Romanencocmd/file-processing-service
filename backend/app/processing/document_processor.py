from pathlib import Path

from docx import Document

from .office_safety import validate_office_archive
from .renderers import write_text_docx, write_text_pdf
from .text_processor import MAX_TEXT_CHARACTERS

MAX_DOCUMENT_PARAGRAPHS = 100_000
MAX_DOCUMENT_TABLE_CELLS = 500_000


def _extract_docx_text(source: Path) -> tuple[str, dict]:
    archive_metadata = validate_office_archive(source, "word/document.xml")
    try:
        document = Document(source)
        parts: list[str] = []
        paragraph_count = 0
        table_cell_count = 0
        character_count = 0

        for paragraph in document.paragraphs:
            paragraph_count += 1
            if paragraph_count > MAX_DOCUMENT_PARAGRAPHS:
                raise ValueError("DOCX contains too many paragraphs")
            text = paragraph.text
            character_count += len(text) + 1
            if character_count > MAX_TEXT_CHARACTERS:
                raise ValueError("DOCX text exceeds the safe extraction limit")
            parts.append(text)

        for table in document.tables:
            for row in table.rows:
                values = [cell.text for cell in row.cells]
                table_cell_count += len(values)
                if table_cell_count > MAX_DOCUMENT_TABLE_CELLS:
                    raise ValueError("DOCX contains too many table cells")
                line = "\t".join(values)
                character_count += len(line) + 1
                if character_count > MAX_TEXT_CHARACTERS:
                    raise ValueError("DOCX text exceeds the safe extraction limit")
                parts.append(line)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("DOCX document is invalid or unsupported") from exc

    return "\n".join(parts), {
        **archive_metadata,
        "paragraph_count": paragraph_count,
        "table_cell_count": table_cell_count,
        "character_count": character_count,
    }


def process_document(
    source: Path,
    output_dir: Path,
    original_name: str,
    target_format: str = "txt",
) -> tuple[Path, str, str, dict]:
    if target_format not in {"txt", "pdf", "docx"}:
        raise ValueError("Unsupported document output format")
    text, metadata = _extract_docx_text(source)

    if target_format == "txt":
        output = output_dir / "extracted.txt"
        output.write_text(text, encoding="utf-8", newline="\n")
        content_type = "text/plain; charset=utf-8"
    elif target_format == "pdf":
        output = output_dir / "converted.pdf"
        write_text_pdf(text, output, f"Converted from {original_name}")
        content_type = "application/pdf"
    else:
        output = output_dir / "normalized.docx"
        write_text_docx(text, output, f"Normalized {original_name}")
        content_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    metadata.update({"source_format": "docx", "target_format": target_format})
    return output, output.name, content_type, metadata
