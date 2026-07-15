from pathlib import Path

from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

MAX_PAGES = 500


def _safe_metadata(value: object, limit: int = 200) -> str | None:
    if value is None:
        return None
    return "".join(character for character in str(value) if character.isprintable())[:limit]


def process_pdf(source: Path, output_dir: Path, original_name: str) -> tuple[Path, str, str, dict]:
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
        "title": _safe_metadata(source_metadata.get("/Title")),
        "author": _safe_metadata(source_metadata.get("/Author")),
        "producer": _safe_metadata(source_metadata.get("/Producer")),
    }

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
