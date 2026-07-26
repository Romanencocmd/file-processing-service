from pathlib import Path

from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from .renderers import write_text_docx

MAX_PAGES = 500
MAX_EXTRACTED_CHARACTERS = 5_000_000


def _safe_metadata(value: object, limit: int = 200) -> str | None:
    if value is None:
        return None
    return "".join(character for character in str(value) if character.isprintable())[:limit]


def process_pdf(
    source: Path,
    output_dir: Path,
    original_name: str,
    target_format: str = "pdf",
) -> tuple[Path, str, str, dict]:
    if target_format not in {"pdf", "txt", "docx"}:
        raise ValueError("Unsupported PDF output format")
    with source.open("rb") as input_file:
        signature = input_file.read(5)
    if signature != b"%PDF-":
        raise ValueError("File does not contain a PDF signature")
    reader = PdfReader(str(source), strict=True)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs are not supported")
    page_count = len(reader.pages)
    if page_count < 1 or page_count > MAX_PAGES:
        raise ValueError(f"PDF must contain between 1 and {MAX_PAGES} pages")

    source_metadata = reader.metadata or {}
    metadata = {
        "page_count": page_count,
        "target_format": target_format,
        "title": _safe_metadata(source_metadata.get("/Title")),
        "author": _safe_metadata(source_metadata.get("/Author")),
        "producer": _safe_metadata(source_metadata.get("/Producer")),
    }

    if target_format in {"txt", "docx"}:
        extracted_parts: list[str] = []
        character_count = 0
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            section = f"--- Page {page_number} ---\n{page_text.strip()}\n"
            character_count += len(section)
            if character_count > MAX_EXTRACTED_CHARACTERS:
                raise ValueError("Extracted PDF text exceeds the safe output limit")
            extracted_parts.append(section)
        extracted_text = "\n".join(extracted_parts)
        metadata["characters_extracted"] = character_count
        if target_format == "txt":
            output = output_dir / "extracted.txt"
            output.write_text(extracted_text, encoding="utf-8", newline="\n")
            return output, "extracted.txt", "text/plain; charset=utf-8", metadata
        output = output_dir / "converted.docx"
        write_text_docx(extracted_text, output, f"Converted from {original_name}")
        return (
            output,
            "converted.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            metadata,
        )

    output = output_dir / "pdf-report.pdf"
    canvas = Canvas(str(output), pagesize=A4, pageCompression=1)
    canvas.setTitle("FileFlow PDF validation report")
    canvas.setFont("Helvetica-Bold", 18)
    canvas.drawString(54, 790, "FileFlow PDF validation report")
    canvas.setFont("Helvetica", 11)
    lines = [
        ("File", _safe_metadata(original_name, 100) or "unnamed.pdf"),
        ("Validation", "Passed"),
        ("Pages", str(page_count)),
        ("Title", metadata["title"] or "Not provided"),
        ("Author", metadata["author"] or "Not provided"),
    ]
    y = 750
    for label, value in lines:
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawString(54, y, f"{label}:")
        canvas.setFont("Helvetica", 11)
        canvas.drawString(130, y, value)
        y -= 24
    canvas.save()

    return output, "pdf-report.pdf", "application/pdf", metadata
