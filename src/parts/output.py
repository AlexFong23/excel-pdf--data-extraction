"""Build the sheets of the results Excel: column order, keywords for empty values
and a check that identifiers are not repeated.

Keywords (no cell is left empty):
  parts, fields of the part:
    no_column_in_file  the table in the file does not have that column
    empty_in_file      the column exists but the cell is empty
  parts.hts_normalized:
    not_normalizable   the HTS does not have a tariff-code shape (see alert)
  parts.alerts:
    no_alerts          it was checked and there was nothing
  rest of the sheets:
    N/A                the data does not apply
    none               it was searched for and nothing was found
"""
import pandas as pd

from parts import vocabulary as voc

SHEET_ORDER = ["files", "headers", "sheets", "columns", "parts", "part_extras", "sheet_comparison"]

COLUMNS = {
    "files": ["file_id", "supplier", "file", "path", "has_header", "sheets", "parts",
              "originating", "non_originating", "review", "incomplete", "conflicts",
              "empty_sheets", "duplicate_of", "error"],
    "sheets": ["sheet_id", "supplier", "file", "sheet", "role", "state", "parts", "title_rows",
               "table_end", "table_end_row", "detection_criteria", "detection_detail"],
    "columns": ["sheet_id", "supplier", "file", "sheet", "column", "original_text", "assigned_to",
                "method", "evidence", "detected_type", "examples"],
    "parts": ["part_id", "supplier", "file", "sheet", "row", "row_type", "row_type_reason",
              "part_number", "supplier_part_number", "customer_part_number", "description",
              "hts", "hts_normalized", "criterion", "producer", "method", "country_of_origin",
              "origin_confirmation", "status", "status_reason", "alerts"],
    "part_extras": ["part_id", "file", "sheet", "cell", "original_title", "extra_field", "value"],
    "sheet_comparison": ["part_id", "supplier", "file", "part_number", "sheet", "row",
                         "result", "in_parts", "differences"],
}

# Columns where empty means "searched for and nothing there" (the rest use N/A).
EMPTY_MEANS_NONE = {
    "files": ["empty_sheets"],
    "sheets": ["detection_criteria", "detection_detail"],
}


# --- parts -----------------------------------------------------------------------------

def field_value(record, field_name):
    value = record.get(field_name) or ""
    if value:
        return value
    return voc.EMPTY_IN_FILE if field_name in record["_table_fields"] else voc.NO_COLUMN


def complete_part(record):
    """Put the keywords in a part record. Returns a new dict."""
    final = dict(record)
    for field_name in voc.FIELDS:
        final[field_name] = field_value(record, field_name)

    if not record.get("hts"):
        final["hts_normalized"] = final["hts"]
    elif record.get("hts_normalized") is None:
        final["hts_normalized"] = voc.NOT_NORMALIZABLE

    if record["row_type"] not in voc.PART_ROW_TYPES:
        final["status"] = voc.NOT_APPLICABLE
        final["status_reason"] = voc.NOT_APPLICABLE
        final["alerts"] = voc.NOT_APPLICABLE
    else:
        alerts = record["_alerts"]
        final["alerts"] = ",".join(alerts) if alerts else voc.NO_ALERTS
    return final


# --- all the sheets --------------------------------------------------------------------

def fill_empty(df, name):
    df = df.copy()
    for column in EMPTY_MEANS_NONE.get(name, []):
        if column in df:
            df[column] = df[column].map(lambda v: voc.NONE if is_empty(v) else v)
    return df.map(lambda v: voc.NOT_APPLICABLE if is_empty(v) else v)


def is_empty(value):
    if value is None:
        return True
    if isinstance(value, float) and pd.isna(value):
        return True
    return isinstance(value, str) and not value.strip()


def check_unique(df, column, name):
    repeated = df[column][df[column].duplicated()]
    if not repeated.empty:
        raise ValueError(f"Repeated identifiers in '{name}.{column}': {sorted(set(repeated))[:5]}")


def build_tables(tables):
    """Receive {sheet: [dict]} and return {sheet: DataFrame} ready to be saved."""
    tables = dict(tables)
    tables["parts"] = [complete_part(r) for r in tables.get("parts", [])]

    result = {}
    for name in SHEET_ORDER:
        rows = tables.get(name, [])
        df = pd.DataFrame(rows)
        if name in COLUMNS:
            df = df.reindex(columns=COLUMNS[name])
        result[name] = fill_empty(df, name)

    check_unique(result["files"], "file_id", "files")
    check_unique(result["sheets"], "sheet_id", "sheets")
    check_unique(result["parts"], "part_id", "parts")
    return result


def save_excel(tables, output_path):
    """Save each table in its sheet, with the first row frozen and filters on."""
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for name in SHEET_ORDER:
            if name not in tables:
                continue
            tables[name].to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for cells in sheet.columns:
                length = max(len(str(c.value)) if c.value is not None else 0 for c in cells[:200])
                sheet.column_dimensions[cells[0].column_letter].width = min(max(length + 2, 10), 50)
