"""Role of each sheet, from its content (and the name as an additional signal).

Order of checks:
  1. instructions   -> ignored (goes first because its texts mention 'NON-ORIGINATING',
                       'EXPORTER' and '8. ORIGIN CRITERION' and would be mistaken for the rest)
  2. header         -> has the EXPORTER block (extracted by the 'exporter' package)
  3. table          -> has a row of recognizable column titles
  4. non-originating signals (title above the table, sheet name, file name)

Each criterion that is met is saved as (code, evidence); the codes are in
vocabulary (DETECTION_*).
"""
from dataclasses import dataclass, field

from exporter import block
from parts import vocabulary as voc
from parts.columns import find_header

NON_ORIGINATING_CRITERIA = {
    voc.DETECTION_TITLE_NON_ORIGINATING,
    voc.DETECTION_SHEET_INELIGIBLE,
    voc.DETECTION_FILE_NE,
}


@dataclass
class SheetRole:
    name: str
    instructions: bool = False
    has_header: bool = False
    table: object = None                           # TableHeader or None
    criteria: list = field(default_factory=list)   # [(code, evidence)]

    def has(self, code):
        return any(c == code for c, _ in self.criteria)

    @property
    def is_non_originating(self):
        return any(c in NON_ORIGINATING_CRITERIA for c, _ in self.criteria)

    @property
    def roles(self):
        if self.instructions:
            return "instructions"
        names = []
        if self.has_header:
            names.append("header")
        if self.table:
            names.append("non_originating_table" if self.is_non_originating else "table")
        return ",".join(names) or voc.NONE


def analyze_sheet(sheet, file_name):
    role = SheetRole(sheet.name)

    if check_instructions(sheet, role):
        return role

    exporter_block = block.locate(sheet, "exporter")
    if exporter_block is not None:
        role.has_header = True
        role.criteria.append((voc.DETECTION_EXPORTER, f"cell {exporter_block.title_cell}"))

    role.table = find_header(sheet)
    if role.table is not None:
        role.criteria.append((voc.DETECTION_TITLES, f"rows {role.table.title_range}"))

    role.criteria.extend(non_originating_signals(sheet, role.table, file_name))
    return role


def check_instructions(sheet, role):
    """Instructions sheet: at least 5 cells of long text and the word INSTRUCTION
    in the content or in the sheet name."""
    long_cells = sum(1 for _, _, t in sheet.walk() if len(t) > voc.LONG_TEXT_LENGTH)
    if long_cells < voc.MIN_LONG_CELLS_INSTRUCTIONS:
        return False

    text_criterion = None
    for row, column, text in sheet.walk():
        if voc.INSTRUCTION_RE.search(text):
            text_criterion = (voc.DETECTION_CONTENT_SAYS_INSTRUCTIONS, f"row {row}")
            break
    if text_criterion is None and voc.INSTRUCTION_RE.search(sheet.name):
        text_criterion = (voc.DETECTION_SHEET_NAME_SAYS_INSTRUCTIONS, f"sheet '{sheet.name}'")
    if text_criterion is None:
        return False

    role.instructions = True
    role.criteria.append(text_criterion)
    role.criteria.append(
        (voc.DETECTION_LONG_TEXT, f"{long_cells} cells of more than {voc.LONG_TEXT_LENGTH} characters")
    )
    return True


def non_originating_signals(sheet, table, file_name):
    signals = []
    row_limit = table.first_row - 1 if table else voc.TITLE_ROWS_WITHOUT_TABLE
    for row, column, text in sheet.walk():
        if row > row_limit:
            break
        mark = voc.INELIGIBLE_RE.search(text)
        if mark:
            signals.append((voc.DETECTION_TITLE_NON_ORIGINATING, f"row {row}: '{mark.group(0)}'"))
            break
    if voc.INELIGIBLE_RE.search(sheet.name):
        signals.append((voc.DETECTION_SHEET_INELIGIBLE, f"sheet '{sheet.name}'"))
    if voc.FILE_NE_RE.search(file_name.rsplit(".", 1)[0]):
        signals.append((voc.DETECTION_FILE_NE, "file name with '-NE'"))
    return signals
