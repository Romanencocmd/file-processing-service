from pathlib import Path
from textwrap import wrap

import reportlab
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

PDF_FONT_NAME = "FileFlowUnicode"
PDF_FONT_PATH = Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"
PDF_MAX_CHARACTERS = 1_000_000


def _pdf_font() -> str:
    if PDF_FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(PDF_FONT_NAME, str(PDF_FONT_PATH)))
    return PDF_FONT_NAME


def write_text_pdf(text: str, output: Path, title: str) -> None:
    if len(text) > PDF_MAX_CHARACTERS:
        raise ValueError(
            f"Text exceeds the {PDF_MAX_CHARACTERS:,} character PDF conversion limit"
        )
    canvas = Canvas(str(output), pagesize=A4, pageCompression=1)
    canvas.setTitle(title[:200])
    font = _pdf_font()
    width, height = A4
    margin = 48
    y = height - margin
    canvas.setFont(font, 10)

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for line in lines:
        wrapped = wrap(
            line.expandtabs(4),
            width=100,
            replace_whitespace=False,
            drop_whitespace=False,
        ) or [""]
        for rendered_line in wrapped:
            if y < margin:
                canvas.showPage()
                canvas.setFont(font, 10)
                y = height - margin
            canvas.drawString(margin, y, rendered_line[:500])
            y -= 14
    canvas.save()


def write_text_docx(text: str, output: Path, title: str) -> None:
    document = Document()
    document.core_properties.title = title[:255]
    document.add_heading(title[:200], level=1)
    for paragraph in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not paragraph:
            document.add_paragraph()
            continue
        for start in range(0, len(paragraph), 10_000):
            document.add_paragraph(paragraph[start : start + 10_000])
    document.save(output)
