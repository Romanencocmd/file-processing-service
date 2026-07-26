import csv
from pathlib import Path

from .tabular import write_table


def process_csv(
    source: Path,
    output_dir: Path,
    _original_name: str,
    target_format: str = "csv",
) -> tuple[Path, str, str, dict]:
    if target_format not in {"csv", "json", "xlsx"}:
        raise ValueError("Unsupported CSV output format")
    filenames = {
        "csv": "validated.csv",
        "json": "converted.json",
        "xlsx": "converted.xlsx",
    }
    content_types = {
        "csv": "text/csv; charset=utf-8",
        "json": "application/json",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    filename = filenames[target_format]
    content_type = content_types[target_format]
    output = output_dir / filename

    with source.open("r", encoding="utf-8-sig", newline="", errors="strict") as input_file:
        reader = csv.reader(input_file, strict=True)
        try:
            headers = next(reader)
        except StopIteration as exc:
            raise ValueError("CSV file is empty") from exc
        metadata = write_table(headers, reader, output, target_format)

    return (
        output,
        filename,
        content_type,
        {
            **metadata,
            "source_format": "csv",
            "target_format": target_format,
        },
    )
