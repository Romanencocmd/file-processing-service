import csv
import json
from collections.abc import Iterable, Sequence
from datetime import date, datetime, time
from pathlib import Path

from openpyxl import Workbook

MAX_ROWS = 100_000
MAX_COLUMNS = 200
MAX_CELL_CHARACTERS = 100_000
FORMULA_PREFIXES = ("=", "+", "-", "@")


def normalize_headers(values: Sequence[object]) -> list[str]:
    headers = [stringify_cell(value).strip() for value in values]
    if not headers or any(not header for header in headers):
        raise ValueError("Table headers cannot be empty")
    if len(headers) > MAX_COLUMNS:
        raise ValueError(f"Table exceeds the {MAX_COLUMNS} column limit")
    if len({header.casefold() for header in headers}) != len(headers):
        raise ValueError("Table headers must be unique")
    return headers


def stringify_cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _safe_spreadsheet_text(value: str) -> str:
    return f"'{value}" if value.lstrip().startswith(FORMULA_PREFIXES) else value


def write_table(
    headers: Sequence[object],
    rows: Iterable[Sequence[object]],
    output: Path,
    target_format: str,
) -> dict:
    normalized_headers = normalize_headers(headers)
    if target_format not in {"csv", "json", "xlsx"}:
        raise ValueError("Unsupported table output format")

    csv_file = None
    json_file = None
    workbook = None
    sheet = None
    if target_format == "csv":
        csv_file = output.open("w", encoding="utf-8", newline="")
        writer = csv.writer(csv_file, lineterminator="\n")
        writer.writerow(normalized_headers)
    elif target_format == "json":
        json_file = output.open("w", encoding="utf-8", newline="\n")
        json_file.write("[\n")
    else:
        workbook = Workbook(write_only=True)
        sheet = workbook.create_sheet("Data")
        sheet.append(normalized_headers)

    row_count = 0
    suspicious_cells = 0
    try:
        for line_number, raw_row in enumerate(rows, start=2):
            values = [stringify_cell(value) for value in raw_row]
            if len(values) != len(normalized_headers):
                raise ValueError(
                    f"Table row {line_number} has an unexpected number of columns"
                )
            if any(len(value) > MAX_CELL_CHARACTERS for value in values):
                raise ValueError(f"Table row {line_number} contains an oversized cell")
            suspicious_cells += sum(
                value.lstrip().startswith(FORMULA_PREFIXES) for value in values if value
            )
            if target_format == "csv":
                writer.writerow([_safe_spreadsheet_text(value) for value in values])
            elif target_format == "json":
                if row_count:
                    json_file.write(",\n")
                json_file.write(
                    json.dumps(
                        dict(zip(normalized_headers, values, strict=True)),
                        ensure_ascii=False,
                    )
                )
            else:
                sheet.append([_safe_spreadsheet_text(value) for value in values])
            row_count += 1
            if row_count > MAX_ROWS:
                raise ValueError(f"Table exceeds the {MAX_ROWS:,} row limit")

        if json_file:
            json_file.write("\n]\n")
        if workbook:
            workbook.save(output)
    finally:
        if csv_file:
            csv_file.close()
        if json_file:
            json_file.close()

    return {
        "headers": normalized_headers,
        "row_count": row_count,
        "column_count": len(normalized_headers),
        "spreadsheet_formula_cells": suspicious_cells,
    }
