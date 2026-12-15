"""Entry point: extract header, sheets, columns and parts from Excel files.

Usage:
    from parts import process_files, save_excel
    tables = process_files(list_of_paths, base_folder)
    save_excel(tables, "output/excel/parts_excel.xlsx")

Values are handled as they come ("" if the cell is empty) during the whole process;
the keywords for empty values (no_column_in_file, N/A...) are added at the end,
in the output module.
"""
from collections import defaultdict
import hashlib
from pathlib import Path

from common.identifiers import Identifiers, row_id, sheet_id
from exporter import extract_exporter
from parts import output
from parts import vocabulary as voc
from parts.columns import add_untitled_columns, infer_by_content, validate_confirmation
from parts.consolidate import compare_sheets
from parts.reading import load_sheets
from parts.roles import analyze_sheet
from parts.rows import data_range, read_rows, values_by_column
from parts.status import calculate_status, value_alerts, ALERT_CONFLICT


# --- One file --------------------------------------------------------------------------

def new_result(path, supplier, file_id):
    base = {"supplier": supplier, "file": path.name}
    return base, {
        "file": {"file_id": file_id, **base, "path": str(path), "error": ""},
        "header": None,
        "sheets": [],
        "columns": [],
        "parts": [],
        "part_extras": [],
        "sheet_comparison": [],
    }


def extract_file(path, supplier, file_id):
    """Return a dictionary with the rows of each output sheet for this file."""
    path = Path(path)
    base, result = new_result(path, supplier, file_id)

    try:
        sheets = load_sheets(path)
    except Exception as error:
        result["file"]["error"] = f"Could not open: {type(error).__name__}: {error}"
        return result

    records = []
    for sheet_number, sheet in enumerate(sheets, start=1):
        current_sheet_id = sheet_id(file_id, sheet_number)
        role = analyze_sheet(sheet, path.name)
        sheet_row = new_sheet_row(current_sheet_id, base, sheet, role)
        result["sheets"].append(sheet_row)

        if role.instructions:
            sheet_row["state"] = voc.STATE_IGNORED
            continue
        if role.has_header and result["header"] is None:
            result["header"] = {"file_id": file_id, **base, **extract_exporter(path)}
        if role.table is None:
            sheet_row["state"] = voc.STATE_NO_TABLE
            continue

        records.extend(read_table(sheet, role, current_sheet_id, base, sheet_row, result))

    remaining, result["sheet_comparison"] = compare_sheets(records)
    result["parts"] = remaining
    staying = {r["part_id"] for r in remaining}
    result["part_extras"] = [e for e in result["part_extras"] if e["part_id"] in staying]
    count_parts_per_sheet(result)
    file_summary(result)
    return result


def new_sheet_row(current_sheet_id, base, sheet, role):
    return {
        "sheet_id": current_sheet_id,
        **base,
        "sheet": sheet.name,
        "role": role.roles,
        "state": "",
        "parts": 0,
        "title_rows": role.table.title_range if role.table else "",
        "table_end": "",
        "table_end_row": "",
        "detection_criteria": ",".join(c for c, _ in role.criteria),
        "detection_detail": " | ".join(f"{c}: {e}" for c, e in role.criteria),
    }


def read_table(sheet, role, current_sheet_id, base, sheet_row, result):
    table = role.table
    data = data_range(sheet, table)
    values = values_by_column(sheet, data.rows)
    add_untitled_columns(table, values)
    validate_confirmation(table, values)
    infer_by_content(table, values)

    sheet_row["table_end"] = data.table_end
    sheet_row["table_end_row"] = data.end_row or ""

    for col in table.columns:
        result["columns"].append({
            "sheet_id": current_sheet_id, **base, "sheet": sheet.name,
            "column": col.letter, "original_text": col.original_text,
            "assigned_to": col.field_name, "method": col.method, "evidence": col.evidence,
            "detected_type": col.detected_type, "examples": col.examples,
        })

    table_fields = table.present_fields()
    records = []
    for row in read_rows(sheet, table, data.rows):
        record = build_record(row, role, current_sheet_id, base, sheet.name, table_fields)
        records.append(record)
        for col, text in row.extras:
            result["part_extras"].append({
                "part_id": record["part_id"], "file": base["file"], "sheet": sheet.name,
                "cell": f"{col.letter}{row.row}", "original_title": col.original_text,
                "extra_field": col.extra_field, "value": text,
            })

    has_parts = any(r["row_type"] in voc.PART_ROW_TYPES for r in records)
    if has_parts:
        sheet_row["state"] = voc.STATE_WITH_DATA
    elif data.table_end == voc.TABLE_END_REFERS_TO_OTHER_SHEET:
        sheet_row["state"] = voc.STATE_REFERS_TO_OTHER_SHEET
    else:
        sheet_row["state"] = voc.STATE_EMPTY
    return records


def build_record(row, role, current_sheet_id, base, sheet_name, table_fields):
    record = {
        "part_id": row_id(current_sheet_id, row.row),
        **base,
        "sheet": sheet_name,
        "row": row.row,
        "row_type": row.type,
        "row_type_reason": row.reason,
    }
    for field_name in voc.FIELDS:
        record[field_name] = row.values.get(field_name, "")
    record["hts_normalized"] = voc.normalize_hts(record["hts"])

    is_part = row.type in voc.PART_ROW_TYPES
    if is_part:
        record["status"], record["status_reason"] = calculate_status(row.values, role)
        record["_alerts"] = value_alerts(row.values)
    else:
        record["status"], record["status_reason"] = "", ""
        record["_alerts"] = None
    # Working data (they start with '_' and do not appear in the Excel).
    record["_sheet_group"] = (
        voc.STATUS_NON_ORIGINATING if role.is_non_originating else voc.STATUS_ORIGINATING
    )
    record["_table_fields"] = table_fields
    return record


def count_parts_per_sheet(result):
    count = defaultdict(int)
    for r in result["parts"]:
        if r["row_type"] in voc.PART_ROW_TYPES:
            count[r["sheet"]] += 1
    for s in result["sheets"]:
        s["parts"] = count.get(s["sheet"], 0)


def file_summary(result):
    parts = [r for r in result["parts"] if r["row_type"] in voc.PART_ROW_TYPES]
    summary = result["file"]
    summary["has_header"] = voc.YES if result["header"] is not None else voc.NO
    summary["sheets"] = len(result["sheets"])
    summary["parts"] = len(parts)
    summary["originating"] = sum(r["status"] == voc.STATUS_ORIGINATING for r in parts)
    summary["non_originating"] = sum(r["status"] == voc.STATUS_NON_ORIGINATING for r in parts)
    summary["review"] = sum(r["status"] == voc.STATUS_REVIEW for r in parts)
    summary["incomplete"] = sum(r["row_type"] == voc.ROW_INCOMPLETE_PART for r in parts)
    summary["conflicts"] = sum(1 for r in parts if r["_alerts"] and ALERT_CONFLICT in r["_alerts"])
    empty = [
        s["sheet"] for s in result["sheets"]
        if s["state"] in (voc.STATE_EMPTY, voc.STATE_REFERS_TO_OTHER_SHEET)
    ]
    summary["empty_sheets"] = " | ".join(empty)


# --- Several files ---------------------------------------------------------------------

def file_hash(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


def process_files(paths, base_folder):
    """Process a list of files under base_folder (the folder with one subfolder per
    supplier). Files that are identical byte by byte are processed only once; the copies
    are noted in 'duplicate_of' with the id of the original.
    Returns {output sheet: DataFrame}."""
    identifiers = Identifiers(base_folder)
    tables = defaultdict(list)
    seen = {}

    for path in sorted(map(Path, paths)):
        if path.name.startswith(".~lock"):
            continue
        supplier = path.parent.name
        file_id = identifiers.file_id(path)
        digest = file_hash(path)
        if digest in seen:
            tables["files"].append({"file_id": file_id, "supplier": supplier,
                                    "file": path.name, "path": str(path), "duplicate_of": seen[digest],
                                    "empty_sheets": voc.NOT_APPLICABLE})
            continue
        seen[digest] = file_id

        result = extract_file(path, supplier, file_id)
        tables["files"].append({**result["file"], "duplicate_of": ""})
        if result["header"]:
            tables["headers"].append(result["header"])
        for name in ("sheets", "columns", "parts", "part_extras", "sheet_comparison"):
            tables[name].extend(result[name])

    return output.build_tables(tables)
