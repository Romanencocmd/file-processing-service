import csv
import json
from pathlib import Path

import pytest
from docx import Document
from openpyxl import Workbook, load_workbook
from PIL import Image
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

from app.processing import ProcessingError, normalize_target_format, process_file


def test_image_is_resized_and_converted(tmp_path: Path) -> None:
    source = tmp_path / "large.png"
    Image.new("RGB", (2400, 1200), "#4f8f68").save(source)

    result = process_file("image", source, tmp_path, source.name)

    assert result.content_type == "image/webp"
    assert result.path.exists()
    with Image.open(result.path) as output:
        assert output.size == (1600, 800)
        assert output.format == "WEBP"


@pytest.mark.parametrize(
    ("target_format", "expected_name", "expected_content_type"),
    [
        ("png", "converted.png", "image/png"),
        ("jpeg", "converted.jpg", "image/jpeg"),
        ("gif", "converted.gif", "image/gif"),
        ("bmp", "converted.bmp", "image/bmp"),
        ("tiff", "converted.tiff", "image/tiff"),
        ("pdf", "converted.pdf", "application/pdf"),
    ],
)
def test_image_conversion_targets(
    tmp_path: Path,
    target_format: str,
    expected_name: str,
    expected_content_type: str,
) -> None:
    source = tmp_path / "transparent.png"
    Image.new("RGBA", (80, 40), (79, 143, 104, 128)).save(source)

    result = process_file("image", source, tmp_path, source.name, target_format)

    assert result.filename == expected_name
    assert result.content_type == expected_content_type
    assert result.metadata["target_format"] == target_format
    if target_format == "pdf":
        assert len(PdfReader(str(result.path)).pages) == 1
    else:
        with Image.open(result.path) as output:
            expected_format = "JPEG" if target_format == "jpeg" else target_format.upper()
            assert output.format == expected_format


@pytest.mark.parametrize(("extension", "image_format"), [("gif", "GIF"), ("bmp", "BMP"), ("tiff", "TIFF")])
def test_additional_image_inputs_are_supported(
    tmp_path: Path,
    extension: str,
    image_format: str,
) -> None:
    source = tmp_path / f"source.{extension}"
    Image.new("RGB", (32, 24), "#4f8f68").save(source, image_format)

    result = process_file("image", source, tmp_path, source.name, "png")

    assert result.metadata["source_format"] == image_format
    assert result.filename == "converted.png"


def test_csv_is_validated_and_normalized(tmp_path: Path) -> None:
    source = tmp_path / "records.csv"
    source.write_text(" name ,email\nAda,ada@example.com\nLinus,=unsafe()\n", encoding="utf-8")

    result = process_file("csv", source, tmp_path, source.name)

    assert result.metadata["row_count"] == 2
    assert result.metadata["headers"] == ["name", "email"]
    assert result.metadata["spreadsheet_formula_cells"] == 1
    with result.path.open(encoding="utf-8", newline="") as output:
        assert next(csv.reader(output)) == ["name", "email"]


def test_csv_is_converted_to_json(tmp_path: Path) -> None:
    source = tmp_path / "records.csv"
    source.write_text("name,role\nAda,Engineer\nLinus,Maintainer\n", encoding="utf-8")

    result = process_file("csv", source, tmp_path, source.name, "json")

    assert result.filename == "converted.json"
    assert result.content_type == "application/json"
    assert json.loads(result.path.read_text(encoding="utf-8")) == [
        {"name": "Ada", "role": "Engineer"},
        {"name": "Linus", "role": "Maintainer"},
    ]


def test_csv_is_converted_to_xlsx_and_neutralizes_formulas(tmp_path: Path) -> None:
    source = tmp_path / "records.csv"
    source.write_text("name,value\nAda,=unsafe()\n", encoding="utf-8")

    result = process_file("csv", source, tmp_path, source.name, "xlsx")

    workbook = load_workbook(result.path, read_only=True, data_only=False)
    try:
        rows = list(workbook.active.iter_rows(values_only=True))
    finally:
        workbook.close()
    assert rows == [("name", "value"), ("Ada", "'=unsafe()")]
    assert result.metadata["spreadsheet_formula_cells"] == 1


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


def test_pdf_text_is_extracted(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    document = Canvas(str(source))
    document.drawString(50, 800, "Convertible text")
    document.save()

    result = process_file("pdf", source, tmp_path, source.name, "txt")

    assert result.filename == "extracted.txt"
    assert result.content_type == "text/plain; charset=utf-8"
    assert "Convertible text" in result.path.read_text(encoding="utf-8")


def test_pdf_is_converted_to_docx(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    document = Canvas(str(source))
    document.drawString(50, 800, "Document text")
    document.save()

    result = process_file("pdf", source, tmp_path, source.name, "docx")

    converted = Document(result.path)
    assert result.filename == "converted.docx"
    assert any("Document text" in paragraph.text for paragraph in converted.paragraphs)


def test_json_is_converted_to_csv(tmp_path: Path) -> None:
    source = tmp_path / "records.json"
    source.write_text(
        json.dumps([{"name": "Ada", "active": True}, {"name": "Linus", "active": False}]),
        encoding="utf-8",
    )

    result = process_file("json", source, tmp_path, source.name, "csv")

    with result.path.open(encoding="utf-8", newline="") as output:
        rows = list(csv.reader(output))
    assert rows == [["name", "active"], ["Ada", "true"], ["Linus", "false"]]
    assert result.metadata["row_count"] == 2


def test_xlsx_is_converted_to_json(tmp_path: Path) -> None:
    source = tmp_path / "records.xlsx"
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "People"
    worksheet.append(["name", "role"])
    worksheet.append(["Ada", "Engineer"])
    workbook.save(source)

    result = process_file("spreadsheet", source, tmp_path, source.name, "json")

    assert json.loads(result.path.read_text(encoding="utf-8")) == [
        {"name": "Ada", "role": "Engineer"}
    ]
    assert result.metadata["source_sheet"] == "People"


def test_text_is_converted_to_pdf_and_docx(tmp_path: Path) -> None:
    source = tmp_path / "notes.md"
    source.write_text("# Notes\nZażółć gęślą jaźń", encoding="utf-8")

    pdf_result = process_file("text", source, tmp_path, source.name, "pdf")
    docx_result = process_file("text", source, tmp_path, source.name, "docx")

    assert len(PdfReader(str(pdf_result.path)).pages) == 1
    converted = Document(docx_result.path)
    assert any("Zażółć" in paragraph.text for paragraph in converted.paragraphs)


def test_docx_is_converted_to_text(tmp_path: Path) -> None:
    source = tmp_path / "document.docx"
    document = Document()
    document.add_heading("Quarterly report", level=1)
    document.add_paragraph("Revenue increased.")
    document.save(source)

    result = process_file("document", source, tmp_path, source.name, "txt")

    text = result.path.read_text(encoding="utf-8")
    assert "Quarterly report" in text
    assert "Revenue increased." in text
    assert result.metadata["archive_entries"] > 0


def test_conversion_target_is_validated_for_source_kind() -> None:
    assert normalize_target_format("image", None) == "webp"
    assert normalize_target_format("image", "jpg") == "jpeg"
    assert normalize_target_format("spreadsheet", None) == "xlsx"
    assert normalize_target_format("document", "pdf") == "pdf"
    with pytest.raises(ProcessingError, match="converted to"):
        normalize_target_format("csv", "pdf")
