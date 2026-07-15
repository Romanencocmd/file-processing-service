import csv
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

from app.processing import ProcessingError, process_file


def test_image_is_resized_and_converted(tmp_path: Path) -> None:
    source = tmp_path / "large.png"
    Image.new("RGB", (2400, 1200), "#4f8f68").save(source)

    result = process_file("image", source, tmp_path, source.name)

    assert result.content_type == "image/webp"
    assert result.path.exists()
    with Image.open(result.path) as output:
        assert output.size == (1600, 800)
        assert output.format == "WEBP"


def test_csv_is_validated_and_normalized(tmp_path: Path) -> None:
    source = tmp_path / "records.csv"
    source.write_text(" name ,email\nAda,ada@example.com\nLinus,=unsafe()\n", encoding="utf-8")

    result = process_file("csv", source, tmp_path, source.name)

    assert result.metadata["row_count"] == 2
    assert result.metadata["headers"] == ["name", "email"]
    assert result.metadata["spreadsheet_formula_cells"] == 1
    with result.path.open(encoding="utf-8", newline="") as output:
        assert next(csv.reader(output)) == ["name", "email"]


def test_csv_rejects_inconsistent_rows(tmp_path: Path) -> None:
    source = tmp_path / "broken.csv"
    source.write_text("name,email\nAda\n", encoding="utf-8")

    with pytest.raises(ProcessingError, match="invalid"):
        process_file("csv", source, tmp_path, source.name)


def test_pdf_report_is_generated(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    document = Canvas(str(source))
    document.drawString(50, 800, "Page one")
    document.showPage()
    document.drawString(50, 800, "Page two")
    document.save()

    result = process_file("pdf", source, tmp_path, source.name)

    assert result.metadata["page_count"] == 2
    assert result.filename == "pdf-report.pdf"
    assert len(PdfReader(str(result.path)).pages) == 1
