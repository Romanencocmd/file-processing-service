from pathlib import Path

from .renderers import write_text_docx, write_text_pdf

MAX_TEXT_CHARACTERS = 5_000_000


def read_safe_text(source: Path) -> str:
    text = source.read_text(encoding="utf-8-sig", errors="strict")
    if "\x00" in text:
        raise ValueError("Text file contains null bytes")
    if len(text) > MAX_TEXT_CHARACTERS:
        raise ValueError(f"Text exceeds the {MAX_TEXT_CHARACTERS:,} character limit")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def process_text(
    source: Path,
    output_dir: Path,
    original_name: str,
    target_format: str = "txt",
) -> tuple[Path, str, str, dict]:
    if target_format not in {"txt", "pdf", "docx"}:
        raise ValueError("Unsupported text output format")
    text = read_safe_text(source)
    source_format = Path(original_name).suffix.lower().lstrip(".") or "txt"

    if target_format == "txt":
        output = output_dir / "converted.txt"
        output.write_text(text, encoding="utf-8", newline="\n")
        content_type = "text/plain; charset=utf-8"
    elif target_format == "pdf":
        output = output_dir / "converted.pdf"
        write_text_pdf(text, output, f"Converted from {original_name}")
        content_type = "application/pdf"
    else:
        output = output_dir / "converted.docx"
        write_text_docx(text, output, f"Converted from {original_name}")
        content_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    return (
        output,
        output.name,
        content_type,
        {
            "source_format": source_format,
            "target_format": target_format,
            "character_count": len(text),
            "line_count": text.count("\n") + 1,
        },
    )
