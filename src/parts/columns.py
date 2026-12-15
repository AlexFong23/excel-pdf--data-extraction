"""Find the titles of a parts table and decide what each column is.

Each column stores:
  - original_text:  the title as it comes (if it spans several rows, joined with ' / ')
  - field_name:     assigned standard field, or 'extra'
  - extra_field:    code of the extra (only if field_name = 'extra')
  - method:         'name', 'approximate_name' or 'content'
  - evidence:       'type: value', several separated by ' | '. Possible types:
                      keyword              word in the title that triggered the rule
                      similar_to           known word the title looks like and the % of similarity
                      value_shape          shape of the values and how many meet it
                      field_already_exists standard field that another column already had
  - detected_type:  shape of its values (informative when the name decided)
  - examples:       first values of the column, separated by ' | '

Order of decision: exact name -> approximate name -> content (only if the title
was not recognized). The origin confirmation column needs title AND content.
"""
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import re

from exporter.sheet import cell_address
from parts import countries
from parts import vocabulary as voc

METHOD_NAME = "name"
METHOD_APPROXIMATE = "approximate_name"
METHOD_CONTENT = "content"
METHOD_NONE = "none"


@dataclass
class Column:
    column: int
    letter: str
    title_parts: list              # texts of the title, from top to bottom
    field_name: str = ""
    extra_field: str = ""
    method: str = METHOD_NONE
    evidence: str = ""
    detected_type: str = ""
    examples: str = ""

    @property
    def original_text(self):
        return " / ".join(self.title_parts)

    def add_evidence(self, text):
        self.evidence = f"{self.evidence} | {text}" if self.evidence else text


@dataclass
class TableHeader:
    first_row: int                 # first row of titles
    last_title_row: int            # last row of titles; the data starts after it
    columns: list = field(default_factory=list)

    def present_fields(self):
        return {c.field_name for c in self.columns if c.field_name in voc.FIELDS}

    @property
    def title_range(self):
        """Title rows in Excel notation: '20:21'."""
        return f"{self.first_row}:{self.last_title_row}"


@dataclass
class Assignment:
    field_name: str
    method: str
    evidence: str
    extra_field: str = ""


# --- Level 1: by name ------------------------------------------------------------------

def clean_title(text):
    return " ".join(text.upper().split())


def is_confirmation_title(text):
    """Filter 1 of the confirmation column (filter 2, on content, comes later)."""
    clean = clean_title(text)
    mark = voc.CONFIRMATION_YES_RE.search(clean)
    if mark and not voc.CONFIRMATION_NO_RE.search(clean):
        return mark.group(0)
    return None


def field_by_name(text, allow_confirmation=True):
    """Return an Assignment or None."""
    clean = clean_title(text)

    if allow_confirmation:
        word = is_confirmation_title(clean)
        if word:
            return Assignment("origin_confirmation", METHOD_NAME, f"keyword: {word}")

    for field_name, pattern, extra_code in voc.NAME_RULES:
        mark = re.search(pattern, clean)
        if mark:
            return Assignment(field_name, METHOD_NAME, f"keyword: {mark.group(0)}", extra_code or "")

    # Approximate: some word in the title looks a lot like a known word.
    for word in re.findall(r"[A-ZÁÉÍÓÚÑ]+", clean):
        for known, field_name in voc.APPROXIMATE_WORDS.items():
            similarity = SequenceMatcher(None, word, known).ratio()
            if similarity >= voc.MIN_SIMILARITY:
                return Assignment(field_name, METHOD_APPROXIMATE, f"similar_to: {known} ({similarity:.0%})")
    return None


def assign_by_name(column, allow_confirmation=True):
    """First the lowest part of the title is tried (the most specific), then the full
    title. E.g. '7. HS TARIFF / CLASSIFICATION / NUMBER (6 digits)':
    'NUMBER (6 digits)' says nothing, but the full title contains 'TARIFF'."""
    if allow_confirmation:
        # The confirmation is checked with the full title, so that a piece like
        # 'OF ORIGIN' (from '10. COUNTRY / OF ORIGIN') does not trigger it.
        word = is_confirmation_title(column.original_text)
        if word:
            column.field_name, column.extra_field = "origin_confirmation", ""
            column.method, column.evidence = METHOD_NAME, f"keyword: {word}"
            return

    attempts = [column.title_parts[-1]]
    if len(column.title_parts) > 1:
        attempts.append(column.original_text)
    for text in attempts:
        assignment = field_by_name(text, allow_confirmation=False)
        if assignment:
            column.field_name = assignment.field_name
            column.extra_field = assignment.extra_field
            column.method = assignment.method
            column.evidence = assignment.evidence
            return
    column.field_name, column.extra_field = "", ""
    column.method, column.evidence = METHOD_NONE, ""


# --- Find the table titles -------------------------------------------------------------

def is_candidate_row(sheet, row):
    """A row is a table title row if it recognizes at least 3 columns by name,
    of which at least 2 are standard fields (the others can be known extras,
    like 'Empresa' in the confirmation formats)."""
    standard, extras = set(), 0
    for _, text in sheet.row(row):
        if len(text) > voc.MAX_COLUMN_TITLE_LENGTH:
            continue
        assignment = field_by_name(text)
        if not assignment:
            continue
        if assignment.field_name in voc.FIELDS:
            standard.add(assignment.field_name)
        elif assignment.method == METHOD_NAME:
            extras += 1
    return (
        len(standard) >= voc.MIN_HEADER_STANDARD_FIELDS
        and len(standard) + extras >= voc.MIN_HEADER_COLUMNS
    )


def is_title_row(sheet, row):
    """A row that continues the titles: short texts, without ':', without values that look
    like data, and most of them with title words, numbering ('7.') or parentheses ('(NC,TV...)')."""
    cells = sheet.row(row)
    if not cells:
        return False
    title_like = 0
    for _, text in cells:
        if len(text) > voc.MAX_COLUMN_TITLE_LENGTH or ":" in text or looks_like_data(text):
            return False
        if has_title_shape(text):
            title_like += 1
    return title_like * 2 >= len(cells)


def has_title_shape(text):
    return bool(
        voc.TITLE_WORD_RE.search(text)
        or voc.NUMBERING_RE.match(text)
        or voc.PARENTHESES_RE.match(text)
    )


def looks_like_data(text):
    """'870830' or '3150H1620' are data; '7.' , 'NUMBER (6 digits)' or '(NC,TV...)' are titles."""
    if voc.HTS_RE.match(text):
        return True
    return voc.looks_like_code(text) and not has_title_shape(text)


def find_header(sheet, max_row=60):
    """Find the first candidate row and extend it upward (1 row)
    and downward (up to 2 rows) if they are also titles."""
    for row in range(1, max_row + 1):
        if not is_candidate_row(sheet, row):
            continue
        start = row - 1 if row > 1 and is_title_row(sheet, row - 1) else row
        end = row
        while end < row + 2 and is_title_row(sheet, end + 1):
            end += 1
        return build_header(sheet, start, end)
    return None


def column_letter(column):
    return cell_address(1, column)[:-1]


def build_header(sheet, start, end):
    parts = {}
    for row in range(start, end + 1):
        for column, text in sheet.row(row):
            parts.setdefault(column, []).append(" ".join(text.split()))
    header = TableHeader(start, end)
    for column in sorted(parts):
        col = Column(column, column_letter(column), parts[column])
        assign_by_name(col)
        header.columns.append(col)
    avoid_repeated_fields(header)
    return header


def avoid_repeated_fields(header):
    """If two columns ended up with the same field, the one with the exact name stays
    (or the first one) and the other becomes extra with the code 'repeated_field'."""
    seen = {}
    for col in header.columns:
        if col.field_name not in voc.FIELDS:
            continue
        if col.field_name not in seen:
            seen[col.field_name] = col
            continue
        previous = seen[col.field_name]
        if previous.method == METHOD_NAME or col.method != METHOD_NAME:
            loser, winner = col, previous
        else:
            loser, winner = previous, col
        loser.add_evidence(f"field_already_exists: {loser.field_name}")
        loser.field_name = voc.EXTRA_FIELD
        loser.extra_field = voc.EXTRA_REPEATED_FIELD
        seen[winner.field_name] = winner


def add_untitled_columns(header, values_by_column):
    """Columns that have data but no title (e.g. comments to the right of the table
    in PACIFIC SUD). They are added so that data is not lost."""
    titled = {c.column for c in header.columns}
    for column, values in values_by_column.items():
        if column not in titled and any(values):
            letter = column_letter(column)
            header.columns.append(Column(column, letter, [f"(no title, column {letter})"]))
    header.columns.sort(key=lambda c: c.column)


# --- Filter 2 of the confirmation: content ---------------------------------------------

def validate_confirmation(header, values_by_column):
    """The column that passed the title filter stays as confirmation only if its values
    are yes/no. If not, it follows the normal title rules."""
    for col in header.columns:
        if col.field_name != "origin_confirmation":
            continue
        values = [v for v in values_by_column.get(col.column, []) if v]
        yes_no = sum(1 for v in values if v.strip().upper() in voc.YES_NO_VALUES)
        if values and yes_no / len(values) >= voc.MIN_CONTENT_SHARE:
            col.add_evidence(f"value_shape: yes_no ({yes_no} of {len(values)})")
        else:
            assign_by_name(col, allow_confirmation=False)
    avoid_repeated_fields(header)


# --- Level 2: by content ---------------------------------------------------------------

@dataclass
class Content:
    type: str
    meet: int = 0
    total: int = 0
    distinct: int = 0

    @property
    def evidence(self):
        if self.type == "empty":
            return "value_shape: empty (0 values)"
        if self.type in ("short_category", "text"):
            return f"value_shape: {self.type} ({self.distinct} distinct values in {self.total})"
        return f"value_shape: {self.type} ({self.meet} of {self.total})"


def describe_content(values):
    """Shape of the values of a column. The shape (HTS, criterion, country...) is checked
    first; whether all the values are the same does not matter."""
    values = [v for v in values if v]
    if not values:
        return Content("empty")
    total = len(values)
    distinct = len(set(values))

    def how_many(condition):
        return sum(1 for v in values if condition(v))

    def enough(meet):
        return meet / total >= voc.MIN_CONTENT_SHARE

    checks = [
        ("hts", lambda v: bool(voc.HTS_RE.match(v))),
        ("criterion", lambda v: v.upper() in voc.CRITERIA),
        ("country_of_origin", countries.is_country),
        ("yes_no", lambda v: v.upper() in voc.YES_NO_VALUES),
        ("number", lambda v: re.fullmatch(r"-?\d+(\.\d+)?", v) is not None),
    ]
    for type_name, condition in checks:
        meet = how_many(condition)
        if enough(meet):
            return Content(type_name, meet, total, distinct)

    meet = how_many(voc.looks_like_code)
    if enough(meet) and distinct / total >= 0.7:
        return Content("part_number", meet, total, distinct)

    meet = how_many(lambda v: " " in v)
    if sum(len(v) for v in values) / total > 12 and enough(meet):
        return Content("description", meet, total, distinct)

    if distinct <= voc.MAX_CATEGORY_VALUES and total > distinct:
        return Content("short_category", total, total, distinct)
    return Content("text", total, total, distinct)


def infer_by_content(header, values_by_column):
    """Describe the content of all the columns. Those not recognized by name
    take the field suggested by their content, only if that field does not already exist
    in the table; otherwise they go to extra as 'unrecognized'."""
    present = header.present_fields()
    for col in header.columns:
        values = values_by_column.get(col.column, [])
        col.examples = " | ".join([v for v in values if v][:3]) or voc.NO_VALUES
        content = describe_content(values)
        col.detected_type = content.type
        if col.method != METHOD_NONE:
            continue

        col.method = METHOD_CONTENT
        col.evidence = content.evidence
        if content.type in voc.FIELDS and content.type not in present:
            col.field_name = content.type
            present.add(content.type)
            continue
        col.field_name = voc.EXTRA_FIELD
        col.extra_field = voc.EXTRA_UNRECOGNIZED
        if content.type in voc.FIELDS:
            col.add_evidence(f"field_already_exists: {content.type}")
