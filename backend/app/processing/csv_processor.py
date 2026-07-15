import csv
from pathlib import Path

MAX_ROWS = 100_000
MAX_COLUMNS = 200
MAX_CELL_CHARACTERS = 100_000
FORMULA_PREFIXES = ("=", "+", "-", "@")


def process_csv(source: Path, output_dir: Path, _original_name: str) -> tuple[Path, str, str, dict]:
    output = output_dir / "validated.csv"
    row_count = 0
    suspicious_cells = 0

    with source.open("r", encoding="utf-8-sig", newline="", errors="strict") as input_file:
        reader = csv.reader(input_file, strict=True)
        try:
            headers = next(reader)
        except StopIteration as exc:
            raise ValueError("CSV file is empty") from exc
        normalized_headers = [header.strip() for header in headers]
        if not normalized_headers or any(not header for header in normalized_headers):
            raise ValueError("CSV headers cannot be empty")
        if len(normalized_headers) > MAX_COLUMNS:
            raise ValueError("CSV contains too many columns")
        if len({header.casefold() for header in normalized_headers}) != len(normalized_headers):
            raise ValueError("CSV headers must be unique")

        with output.open("w", encoding="utf-8", newline="") as output_file:
            writer = csv.writer(output_file, lineterminator="\n")
            writer.writerow(normalized_headers)
            for line_number, row in enumerate(reader, start=2):
                if len(row) != len(normalized_headers):
                    raise ValueError(f"CSV row {line_number} has an unexpected number of columns")
                if any(len(cell) > MAX_CELL_CHARACTERS for cell in row):
                    raise ValueError(f"CSV row {line_number} contains an oversized cell")
                suspicious_cells += sum(cell.lstrip().startswith(FORMULA_PREFIXES) for cell in row if cell)
                writer.writerow(row)
                row_count += 1
                if row_count > MAX_ROWS:
                    raise ValueError(f"CSV exceeds the {MAX_ROWS:,} row limit")

    return (
        output,
        "validated.csv",
        "text/csv",
        {
            "headers": normalized_headers,
            "row_count": row_count,
            "column_count": len(normalized_headers),
            "spreadsheet_formula_cells": suspicious_cells,
        },
    )
