"""Locate and read the block of a role (EXPORTER, CERTIFIER...) inside a sheet."""
from dataclasses import dataclass, field

from exporter import patterns
from exporter.sheet import cell_address

# Why a block stopped being read (saved in headers.ended_by).
ENDED_BY_EMPTY_ROWS = "3_empty_rows_in_a_row"
ENDED_BY_NEXT_SECTION = "next_section"
ENDED_BY_MAX_ROWS = f"max_{patterns.MAX_TEXT_ROWS}_text_rows"

# How the fields of a block were found (saved in headers.method).
METHOD_LABELS = "labels"
METHOD_LOOSE_LINES = "loose_lines"
METHOD_BOTH = "labels_and_loose_lines"


@dataclass
class Block:
    """Area of the sheet that belongs to a role."""
    role: str
    title_row: int
    from_column: int
    to_column: int | None   # None = to the end of the row
    last_row: int           # last row that belongs to the block
    ended_by: str

    @property
    def title_cell(self):
        return cell_address(self.title_row, self.from_column)

    @property
    def rows_read(self):
        return f"{self.title_row + 1}:{self.last_row}"


@dataclass
class Reading:
    """What was obtained from a block."""
    fields: dict = field(default_factory=dict)        # {field: value}
    lines: list = field(default_factory=list)         # [(row, column, text)] in reading order
    used: set = field(default_factory=set)            # cells that were assigned to a field
    method: str = ""

    @property
    def full_text(self):
        """Rule 9: all the text of the block, without interpreting it."""
        return " | ".join(text for _, _, text in self.lines)

    @property
    def unclassified(self):
        return " | ".join(
            text for row, column, text in self.lines if (row, column) not in self.used
        )


# --- Locate ----------------------------------------------------------------------------

def locate(sheet, role):
    """Find the block of a role. Returns None if the sheet does not have that title."""
    title = find_title(sheet, role)
    if title is None:
        return None
    title_row, from_column = title

    to_column = column_limit(sheet, title_row, from_column)
    last_row, ended_by = final_row(sheet, title_row, from_column, to_column)

    return Block(role, title_row, from_column, to_column, last_row, ended_by)


def find_title(sheet, role):
    """Rule 1: first cell that is the title of the role (e.g. '1. EXPORTER NAME, ADDRESS...')."""
    for row, column, text in sheet.walk():
        if patterns.is_role_title(text, role):
            return row, column
    return None


def column_limit(sheet, title_row, from_column):
    """Templates put sections side by side (e.g. EXPORTER on the left and BLANKET
    PERIOD on the right). The block ends one column before the next section."""
    for column, text in sheet.row(title_row, from_column=from_column + 1):
        if patterns.is_section_title(text):
            return column - 1
    return None


def final_row(sheet, title_row, from_column, to_column):
    """Rule 2. Reading stops at whichever happens first:
      - the title of another section appears,
      - there are 3 empty rows in a row,
      - 7 rows with text have been read.
    Returns (last row of the block, reason).
    """
    rows_with_text = 0
    consecutive_empty = 0
    row = title_row

    while True:
        row += 1
        cells = sheet.row(row, from_column, to_column)

        if not cells:
            consecutive_empty += 1
            if consecutive_empty == patterns.MAX_CONSECUTIVE_EMPTY_ROWS:
                return row - consecutive_empty, ENDED_BY_EMPTY_ROWS
            continue

        if any(patterns.is_section_title(text) for _, text in cells):
            return row - 1, ENDED_BY_NEXT_SECTION

        consecutive_empty = 0
        rows_with_text += 1
        if rows_with_text == patterns.MAX_TEXT_ROWS:
            return row, ENDED_BY_MAX_ROWS


# --- Read ------------------------------------------------------------------------------

def read(sheet, block):
    """Rules 3 to 8: turn the block into fields."""
    reading = Reading()
    unlabeled_lines_at_start = []
    last_field = None
    found_labels = False

    for row_number in range(block.title_row + 1, block.last_row + 1):
        cells = sheet.row(row_number, block.from_column, block.to_column)
        reading.lines.extend((row_number, column, text) for column, text in cells)
        if not cells:
            continue

        fields_in_row = read_row_labels(row_number, cells, reading)

        if fields_in_row:
            found_labels = True
            last_field = fields_in_row[-1]
        elif last_field is not None:
            append_to_last_field(row_number, cells, last_field, reading)
        else:
            unlabeled_lines_at_start.extend(
                (row_number, column, text) for column, text in cells
            )

    if unlabeled_lines_at_start:
        classify_by_shape(unlabeled_lines_at_start, reading)

    if found_labels and unlabeled_lines_at_start:
        reading.method = METHOD_BOTH
    elif found_labels:
        reading.method = METHOD_LABELS
    else:
        reading.method = METHOD_LOOSE_LINES
    return reading


def read_row_labels(row_number, cells, reading):
    """Rules 3 to 6: check all the cells of the row, left to right.

    Each label takes its value from the same cell (if it comes after ':') or from the
    next cell with text on its right. Returns the fields found in the row.
    """
    found = []
    position = 0

    while position < len(cells):
        column, text = cells[position]
        label = patterns.detect_label(text)
        position += 1

        if label is None:
            continue

        field_name, value = label
        found.append(field_name)
        reading.used.add((row_number, column))

        next_is_value = (
            position < len(cells) and patterns.detect_label(cells[position][1]) is None
        )
        if value is None and next_is_value:
            value_column, value = cells[position]
            reading.used.add((row_number, value_column))
            position += 1

        if value:
            add_value(reading.fields, field_name, value)

    return found


def append_to_last_field(row_number, cells, last_field, reading):
    """Rule 7: a row without labels after a field -> continuation of that field
    (usually the second line of the address)."""
    text = " ".join(text for _, text in cells)
    add_value(reading.fields, last_field, text)
    reading.used.update((row_number, column) for column, _ in cells)


def classify_by_shape(lines, reading):
    """Rule 8, for lines without a label that have no previous field to attach to.

    The first line is always the name. The others are recognized by their shape
    (email, tax, country, phone) and whatever is not recognized is joined as the address.
    What already came with a label has priority and is not overwritten.
    """
    row, column, first = lines[0]
    reading.fields.setdefault("name", first)
    reading.used.add((row, column))

    address_parts = []
    for row, column, text in lines[1:]:
        reading.used.add((row, column))
        if patterns.is_email(text):
            reading.fields.setdefault("email", text)
        elif patterns.is_tax(text):
            reading.fields.setdefault("tax_id", patterns.remove_tax_prefix(text))
        elif patterns.is_country(text):
            reading.fields.setdefault("country", text)
        elif patterns.is_phone(text):
            reading.fields.setdefault("phone", text)
        else:
            address_parts.append(text)

    if address_parts:
        reading.fields.setdefault("address", ", ".join(address_parts))


def add_value(fields, field_name, value):
    """If the field already has a value, the new one is appended separated by a comma."""
    if field_name in fields:
        fields[field_name] = f"{fields[field_name]}, {value}"
    else:
        fields[field_name] = value
