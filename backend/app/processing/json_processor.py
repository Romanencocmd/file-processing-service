import json
from pathlib import Path

from .tabular import MAX_COLUMNS, MAX_ROWS, write_table
from .text_processor import MAX_TEXT_CHARACTERS


def _json_rows(payload: object) -> tuple[list[str], list[list[object]]]:
    if isinstance(payload, dict):
        records = [payload]
    elif isinstance(payload, list) and all(isinstance(item, dict) for item in payload):
        records = payload
    else:
        raise ValueError("JSON must be an object or an array of objects")
    if len(records) > MAX_ROWS:
        raise ValueError(f"JSON exceeds the {MAX_ROWS:,} row limit")

    headers: list[str] = []
    seen: set[str] = set()
    for record in records:
        for key in record:
            header = str(key).strip()
            if not header:
                raise ValueError("JSON object keys cannot be empty")
            folded = header.casefold()
            if folded not in seen:
                seen.add(folded)
                headers.append(header)
                if len(headers) > MAX_COLUMNS:
                    raise ValueError(f"JSON exceeds the {MAX_COLUMNS} column limit")
    if not headers:
        raise ValueError("JSON does not contain any object fields")
    rows = [[record.get(header) for header in headers] for record in records]
    return headers, rows


def process_json(
    source: Path,
    output_dir: Path,
    _original_name: str,
    target_format: str = "json",
) -> tuple[Path, str, str, dict]:
    if target_format not in {"json", "csv", "xlsx", "txt"}:
        raise ValueError("Unsupported JSON output format")
    try:
        raw_text = source.read_text(encoding="utf-8-sig", errors="strict")
        if len(raw_text) > MAX_TEXT_CHARACTERS:
            raise ValueError("JSON text exceeds the safe parsing limit")
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON is invalid near line {exc.lineno}") from exc
    except RecursionError as exc:
        raise ValueError("JSON nesting is too deep") from exc

    headers, rows = _json_rows(payload)
    if target_format in {"json", "txt"}:
        output = output_dir / (
            "validated.json" if target_format == "json" else "converted.txt"
        )
        output.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
            newline="\n",
        )
        metadata = {
            "headers": headers,
            "row_count": len(rows),
            "column_count": len(headers),
            "character_count": len(raw_text),
        }
        content_type = (
            "application/json"
            if target_format == "json"
            else "text/plain; charset=utf-8"
        )
    else:
        filenames = {
            "csv": "converted.csv",
            "xlsx": "converted.xlsx",
        }
        content_types = {
            "csv": "text/csv; charset=utf-8",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        }
        output = output_dir / filenames[target_format]
        metadata = write_table(headers, rows, output, target_format)
        content_type = content_types[target_format]

    metadata.update({"source_format": "json", "target_format": target_format})
    return output, output.name, content_type, metadata
