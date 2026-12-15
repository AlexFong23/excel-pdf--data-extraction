"""Read the data rows of a table and decide what each one is.

Each row answers two questions: does it have a part number? Does it have a classification
(hts, criterion or country_of_origin)? If the answer is "no", it matters whether the table
has the column.

  row_type          row_type_reason                  when
  part              number_and_classification        number + at least one classification field
  part              table_without_classification     number; the table has no classification columns
  part              table_without_number             description + classification; the table has no number
  incomplete_part   number_without_classification    number; the classification columns are empty
  incomplete_part   classification_without_number    classification; the number column is empty
  row_without_part  no_number_or_classification      text only (category titles, notes, legends)
"""
from dataclasses import dataclass, field

from parts import vocabulary as voc
from parts.reading import last_row


@dataclass
class DataRange:
    rows: list                    # row numbers with text, between the titles and the end of the table
    table_end: str                # category of the end mark (vocabulary.TABLE_END_MARKS)
    end_row: int | None = None    # row where the end mark is (None if the sheet ended)


@dataclass
class Row:
    row: int
    type: str = ""
    reason: str = ""
    values: dict = field(default_factory=dict)    # {standard field: text}
    extras: list = field(default_factory=list)    # [(Column, text)]


def end_mark(text):
    for expression, category in voc.TABLE_END_MARKS:
        if expression.search(text):
            return category
    return None


def data_range(sheet, header):
    """From the row after the titles to an end mark or the end of the sheet."""
    rows = []
    for number in range(header.last_title_row + 1, last_row(sheet) + 1):
        cells = sheet.row(number)
        if not cells:
            continue
        for _, text in cells:
            category = end_mark(text)
            if category:
                return DataRange(rows, category, number)
        rows.append(number)
    return DataRange(rows, voc.END_OF_SHEET)


def values_by_column(sheet, rows):
    """{column: [text of each row in the range]} for all the columns with some data."""
    row_set = set(rows)
    columns = {col for (row, col) in sheet.cells if row in row_set}
    return {col: [sheet.text(r, col) or "" for r in rows] for col in columns}


def read_rows(sheet, header, row_numbers):
    """Build each Row with its values per field and its extras, and classify it."""
    rows = []
    for number in row_numbers:
        row = Row(number)
        for col in header.columns:
            text = sheet.text(number, col.column) or ""
            if not text:
                continue
            if col.field_name in voc.FIELDS:
                row.values[col.field_name] = text
            else:
                row.extras.append((col, text))
        if row.values or row.extras:
            rows.append(row)
    classify(rows, header)
    return rows


def classify(rows, header):
    present = header.present_fields()
    table_has_number = any(c in present for c in voc.NUMBER_FIELDS)
    table_has_classification = any(c in present for c in voc.CLASSIFICATION_FIELDS)

    for row in rows:
        numbers = [row.values[c] for c in voc.NUMBER_FIELDS if row.values.get(c)]
        has_code = any(voc.looks_like_code(n) for n in numbers)
        has_classification = any(row.values.get(c) for c in voc.CLASSIFICATION_FIELDS)

        if numbers and has_classification:
            row.type, row.reason = voc.ROW_PART, "number_and_classification"
        elif has_code and not table_has_classification:
            row.type, row.reason = voc.ROW_PART, "table_without_classification"
        elif has_code:
            row.type, row.reason = voc.ROW_INCOMPLETE_PART, "number_without_classification"
        elif not table_has_number and row.values.get("description") and has_classification:
            row.type, row.reason = voc.ROW_PART, "table_without_number"
        elif has_classification:
            row.type, row.reason = voc.ROW_INCOMPLETE_PART, "classification_without_number"
        else:
            row.type, row.reason = voc.ROW_WITHOUT_PART, "no_number_or_classification"
