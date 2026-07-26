from pathlib import Path

from openpyxl import load_workbook

from .office_safety import validate_office_archive
from .tabular import write_table


def process_spreadsheet(
    source: Path,
    output_dir: Path,
    _original_name: str,
    target_format: str = "xlsx",
) -> tuple[Path, str, str, dict]:
    if target_format not in {"xlsx", "csv", "json"}:
        raise ValueError("Unsupported spreadsheet output format")
    archive_metadata = validate_office_archive(source, "xl/workbook.xml")
    try:
        workbook = load_workbook(
            source,
            read_only=True,
            data_only=False,
            keep_links=False,
        )
        if not workbook.sheetnames:
            raise ValueError("XLSX workbook does not contain a worksheet")
        worksheet = workbook[workbook.sheetnames[0]]
        values = worksheet.iter_rows(values_only=True)
        try:
            headers = list(next(values))
        except StopIteration as exc:
            raise ValueError("XLSX worksheet is empty") from exc
        while headers and headers[-1] is None:
            headers.pop()
        if not headers:
            raise ValueError("XLSX worksheet headers cannot be empty")

        def normalized_rows():
            for row_number, raw_row in enumerate(values, start=2):
                row = list(raw_row)
                if not any(value is not None for value in row):
                    continue
                if any(value is not None for value in row[len(headers) :]):
                    raise ValueError(
                        f"XLSX row {row_number} contains data beyond the header columns"
                    )
                yield (row + [None] * len(headers))[: len(headers)]

        filenames = {
            "xlsx": "normalized.xlsx",
            "csv": "converted.csv",
            "json": "converted.json",
        }
        content_types = {
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "csv": "text/csv; charset=utf-8",
            "json": "application/json",
        }
        output = output_dir / filenames[target_format]
        metadata = write_table(headers, normalized_rows(), output, target_format)
        metadata.update(
            {
                **archive_metadata,
                "source_format": "xlsx",
                "target_format": target_format,
                "source_sheet": worksheet.title[:200],
                "sheet_count": len(workbook.sheetnames),
            }
        )
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("XLSX workbook is invalid or unsupported") from exc
    finally:
        if "workbook" in locals():
            workbook.close()

    return output, output.name, content_types[target_format], metadata
