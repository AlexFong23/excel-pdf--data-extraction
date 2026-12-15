"""Entry point: extract the exporter data from an Excel file."""
from dataclasses import dataclass, asdict
from pathlib import Path

import pandas as pd

from exporter import block, patterns
from exporter.sheet import Sheet, cell_address

SOURCE_OWN = "own"
PHONE_FROM_SIGNATURE = "signature_section"


@dataclass
class ExporterResult:
    """One row of the final result (one per file)."""
    file: str
    path: str
    sheet: str | None = None
    exporter_name: str | None = None
    exporter_address: str | None = None
    exporter_country: str | None = None
    exporter_phone: str | None = None
    exporter_email: str | None = None
    exporter_tax_id: str | None = None
    exporter_source: str | None = None          # "own" or the role the data was taken from
    exporter_full_text: str | None = None
    exporter_unclassified: str | None = None
    exporter_block_text: str | None = None      # what the EXPORTER block said, if it was a reference
    phone_from: str | None = None               # cell the phone came from, if it came from the signature
    completed_fields: str | None = None         # fields filled from another block of the same company
    method: str | None = None
    title_cell: str | None = None
    rows_read: str | None = None
    ended_by: str | None = None
    error: str | None = None


def extract_exporter(path):
    """Read the file and return a dictionary with the exporter data."""
    path = Path(path)
    result = ExporterResult(file=path.name, path=str(path))

    try:
        sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=object)
    except Exception as error:
        result.error = f"Could not open: {type(error).__name__}: {error}"
        return asdict(result)

    for sheet_name, df in sheets.items():
        sheet = Sheet.from_dataframe(sheet_name, df)
        if block.locate(sheet, "exporter") is None:
            continue
        fill_from_sheet(result, sheet)
        return asdict(result)

    result.error = "EXPORTER section not found in any sheet"
    return asdict(result)


def fill_from_sheet(result, sheet):
    result.sheet = sheet.name

    exporter_block = block.locate(sheet, "exporter")
    exporter_reading = block.read(sheet, exporter_block)

    final_block, final_reading, source = follow_reference(sheet, exporter_block, exporter_reading)

    for field_name in patterns.FIELDS:
        setattr(result, f"exporter_{field_name}", final_reading.fields.get(field_name))

    result.exporter_source = source
    result.exporter_full_text = final_reading.full_text
    result.exporter_unclassified = final_reading.unclassified or None
    result.method = final_reading.method
    result.title_cell = final_block.title_cell
    result.rows_read = final_block.rows_read
    result.ended_by = final_block.ended_by
    if source != SOURCE_OWN:
        result.exporter_block_text = exporter_reading.full_text

    if not result.exporter_phone:
        phone, cell = find_phone_in_signature(sheet)
        if phone:
            result.exporter_phone = phone
            result.phone_from = f"{PHONE_FROM_SIGNATURE} ({cell})"

    complete_from_same_company(result, sheet)


def follow_reference(sheet, exporter_block, exporter_reading):
    """If the EXPORTER block says 'SAME AS CERTIFIER' (or another role), the data is taken
    from the block of that role. Returns (block, reading, source)."""
    referred_role = patterns.find_reference(exporter_reading.full_text)
    if referred_role is None or referred_role == "exporter":
        return exporter_block, exporter_reading, SOURCE_OWN

    referred_block = block.locate(sheet, referred_role)
    if referred_block is None:
        return exporter_block, exporter_reading, f"{SOURCE_OWN} ({referred_role}_section_not_found)"

    return referred_block, block.read(sheet, referred_block), referred_role


def find_phone_in_signature(sheet):
    """The phone is sometimes far from the block, next to the signature
    (e.g. '11 d. TELEPHONE NUMBERS'). It always belongs to the exporter.

    Because of merged cells, the number can be shifted away from its label, so a window
    is checked: up to SIGNATURE_PHONE_DISTANCE rows down and columns to the right.
    The closest cell with at least 7 digits is taken.
    Returns (phone, cell) or (None, None).
    """
    for row, column, text in sheet.walk():
        if len(text) > 60 or not patterns.SIGNATURE_PHONE_LABEL_RE.search(text):
            continue
        for value_row, value_column in nearby_cells(row, column, patterns.SIGNATURE_PHONE_DISTANCE):
            value = sheet.text(value_row, value_column)
            if value and patterns.count_digits(value) >= 7:
                return value, cell_address(value_row, value_column)
    return None, None


def nearby_cells(row, column, distance):
    """Cells to the right and below (row, column), from the closest to the farthest.
    The label cell itself is not included."""
    positions = [
        (row + down, column + right)
        for down in range(distance + 1)
        for right in range(distance + 1)
        if (down, right) != (0, 0)
    ]
    return sorted(positions, key=lambda position: (position[0] - row) + (position[1] - column))


# --- Complete empty fields with another block of the same company ----------------------

ROLES_TO_COMPLETE_FROM = ["certifier", "producer"]   # not importer: it is another company


def complete_from_same_company(result, sheet):
    """If the exporter has empty fields, they are searched in CERTIFIER and PRODUCER,
    only if that block belongs to the same company. It counts as the same company if one of
    these matches, in this order: the name, the email or the tax ID. If nothing matches,
    nothing is filled in."""
    completed = []

    for role in ROLES_TO_COMPLETE_FROM:
        empty = [name for name in patterns.FIELDS if not getattr(result, f"exporter_{name}")]
        if not empty:
            break

        role_block = block.locate(sheet, role)
        if role_block is None:
            continue
        role_fields = block.read(sheet, role_block).fields

        matched_by = same_company(result, role_fields)
        if matched_by is None:
            continue

        for name in empty:
            value = role_fields.get(name)
            if value:
                setattr(result, f"exporter_{name}", value)
                completed.append(f"{name} <- {role} (matched_by {matched_by})")

    result.completed_fields = "; ".join(completed) or None


def same_company(result, other_block_fields):
    """Return why it is considered the same company ('name', 'email' or 'tax_id'),
    or None if nothing matches. Only data present in both blocks is compared."""
    comparisons = [
        ("name", result.exporter_name, other_block_fields.get("name"), patterns.normalize_name),
        ("email", result.exporter_email, other_block_fields.get("email"), patterns.normalize_email),
        ("tax_id", result.exporter_tax_id, other_block_fields.get("tax_id"), patterns.normalize_tax),
    ]
    for criterion, exporter_value, other_value, normalize in comparisons:
        if exporter_value and other_value and normalize(exporter_value) == normalize(other_value):
            return criterion
    return None
