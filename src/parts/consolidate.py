"""Compare sheets of the same file that repeat parts (EXCELL case).

Only sheets of the same group are compared (originating with originating, non-originating
with non-originating) and only if there are 2 or more sheets with parts in that group.
The comparison is by part number (ignoring case and spaces), or by description + HTS if
there is no number.

Result for each appearance of the part (one row per sheet and Excel row):
  identical               appears in several sheets with the same data; in 'parts' only the
                          most complete one stays (in_parts = yes), the others do not (in_parts = no)
  conflict                appears in several sheets with different data; all of them stay in
                          'parts' with the alert conflict_between_sheets
  only_in_one_sheet       the file was compared, but this part is in a single sheet
  repeated_in_same_sheet  the same sheet has it more than once; all of them stay
"""
from collections import defaultdict

from parts import vocabulary as voc
from parts.status import ALERT_CONFLICT

FIELDS_TO_COMPARE = ["hts_normalized", "criterion", "country_of_origin", "method", "producer"]


def key(record):
    for field_name in voc.NUMBER_FIELDS:
        if record.get(field_name):
            return voc.normalize_part(record[field_name])
    return voc.normalize_part(record.get("description", "")) + "|" + (record.get("hts_normalized") or "")


def display_name(record):
    for field_name in voc.NUMBER_FIELDS:
        if record.get(field_name):
            return record[field_name]
    return record.get("description", "")


def compare_sheets(records):
    """Receive the records of a file. Return (records that stay, comparison rows)."""
    groups = defaultdict(list)
    for r in records:
        if r["row_type"] in voc.PART_ROW_TYPES:
            groups[r["_sheet_group"]].append(r)

    discarded = set()
    comparison = []
    for group_records in groups.values():
        if len({r["sheet"] for r in group_records}) < 2:
            continue
        by_key = defaultdict(list)
        for r in group_records:
            by_key[key(r)].append(r)
        for appearances in by_key.values():
            comparison.extend(compare_appearances(appearances, discarded))

    remaining = [r for r in records if r["part_id"] not in discarded]
    return remaining, comparison


def comparison_row(record, result, in_parts, differences):
    return {
        "part_id": record["part_id"],
        "supplier": record["supplier"],
        "file": record["file"],
        "part_number": display_name(record),
        "sheet": record["sheet"],
        "row": record["row"],
        "result": result,
        "in_parts": voc.YES if in_parts else voc.NO,
        "differences": differences or voc.NONE,
    }


def different_fields(appearances):
    different = []
    for field_name in FIELDS_TO_COMPARE:
        values = {(r.get(field_name) or "").upper() for r in appearances if r.get(field_name)}
        if len(values) > 1:
            different.append(field_name)
    return different


def compare_appearances(appearances, discarded):
    sheets = [r["sheet"] for r in appearances]

    if len(appearances) == 1:
        return [comparison_row(appearances[0], "only_in_one_sheet", True, "")]

    if len(sheets) != len(set(sheets)):
        return [comparison_row(r, "repeated_in_same_sheet", True, "") for r in appearances]

    different = different_fields(appearances)
    if different:
        rows = []
        for r in appearances:
            r["_alerts"].append(ALERT_CONFLICT)
            detail = " | ".join(f"{name}={r.get(name) or voc.EMPTY_IN_FILE}" for name in different)
            rows.append(comparison_row(r, "conflict", True, detail))
        return rows

    # Identical: the one with the most filled fields stays.
    ordered = sorted(appearances, key=lambda r: sum(1 for c in voc.FIELDS if r.get(c)), reverse=True)
    rows = [comparison_row(ordered[0], "identical", True, "")]
    for r in ordered[1:]:
        discarded.add(r["part_id"])
        rows.append(comparison_row(r, "identical", False, ""))
    return rows
