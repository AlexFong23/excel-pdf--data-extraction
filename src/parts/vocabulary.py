"""Vocabulary: everything that depends on "how the text is written" in the parts tables.

If a file shows up with another way of writing a column or a title, it is added here
and the reading logic does not need to change. All the codes that appear in the results
Excel are defined in this file.

The regular expressions that match certificate text (column titles, YES/NO values, end
of table marks) are NOT translated: they must match the real text of the certificates,
which comes in English and Spanish.
"""
import re

# --- Standard fields of a part, in the order they are saved ----------------------------

FIELDS = [
    "part_number",
    "supplier_part_number",
    "customer_part_number",
    "description",
    "hts",
    "criterion",
    "producer",
    "method",
    "country_of_origin",
    "origin_confirmation",
]

# Fields that count as the "classification" of a part.
CLASSIFICATION_FIELDS = ["hts", "criterion", "country_of_origin"]

# Fields that identify a part (any of the three numbers).
NUMBER_FIELDS = ["part_number", "supplier_part_number", "customer_part_number"]

EXTRA_FIELD = "extra"


# --- Keywords so that no cell is left empty in the result ------------------------------

NOT_APPLICABLE = "N/A"                     # the data does not apply to that row or sheet
NONE = "none"                              # it was searched for and nothing was found
NO_COLUMN = "no_column_in_file"            # the table in the file does not have that column
EMPTY_IN_FILE = "empty_in_file"            # the column exists but the cell is empty
NOT_NORMALIZABLE = "not_normalizable"      # the HTS does not have a tariff-code shape
NO_ALERTS = "no_alerts"
NO_VALUES = "no_values"
YES, NO = "yes", "no"


# --- Status of a part and type of row --------------------------------------------------

STATUS_ORIGINATING = "originating"
STATUS_NON_ORIGINATING = "non_originating"
STATUS_REVIEW = "review"

ROW_PART = "part"
ROW_INCOMPLETE_PART = "incomplete_part"
ROW_WITHOUT_PART = "row_without_part"
PART_ROW_TYPES = (ROW_PART, ROW_INCOMPLETE_PART)


# --- Level 1: recognize a column by its name -------------------------------------------
# They are checked in this order; the first rule that matches wins.
# Each rule: (field, expression, extra code). The extra code only applies to 'extra'.

NAME_RULES = [
    # Columns we know are NOT standard fields: they are saved in part_extras.
    (EXTRA_FIELD, r"INDICATOR", "certification_indicator"),
    (EXTRA_FIELD, r"\bREFERENCE\b", "reference_code"),      # \b: so it does not catch 'PREFERENCE'
    (EXTRA_FIELD, r"CATEGORY", "part_category"),
    (EXTRA_FIELD, r"ACCUM", "accumulation_value"),
    (EXTRA_FIELD, r"\bNOTES?\b", "notes"),
    (EXTRA_FIELD, r"LABOR", "labor_content"),
    (EXTRA_FIELD, r"^EMPRESA$", "company"),
    (EXTRA_FIELD, r"^SUPPLIER\s*/\s*PROVEEDOR$", "supplier_in_table"),
    # Part numbers.
    ("supplier_part_number", r"SUPPLIER\s+PART", None),
    ("customer_part_number", r"CUSTOMER\s+PART", None),
    ("part_number", r"\bPART\s*(NUMBER|NO\b|#)", None),
    ("part_number", r"NO\.?\s*(DE\s+)?PARTE", None),
    ("part_number", r"\bITEM\b", None),
    ("part_number", r"\bPART$", None),                      # 'ConMet Part'
    # Classification.
    ("description", r"DESCRIP", None),
    ("hts", r"\bHTS\b|TARIFF|\bHTC\b|FRACCI", None),
    ("criterion", r"CRITERI|PREFERENCE", None),
    ("method", r"METHOD", None),
    ("producer", r"PRODUCER", None),
    ("country_of_origin", r"COUNTRY|\bOF\s+ORIGIN\b|ORIGEN|\bPA[IÍ]S\b", None),
]

# Extra codes that do not come from a name rule.
EXTRA_UNRECOGNIZED = "unrecognized"       # the title does not match any rule
EXTRA_REPEATED_FIELD = "repeated_field"   # another column already had that standard field

# Words for approximate recognition (typos such as 'Descrption').
APPROXIMATE_WORDS = {
    "DESCRIPTION": "description",
    "TARIFF": "hts",
    "CRITERION": "criterion",
    "COUNTRY": "country_of_origin",
    "METHOD": "method",
    "PRODUCER": "producer",
}
MIN_SIMILARITY = 0.85


# --- Origin confirmation column (YES/NO) -----------------------------------------------
# It counts as a confirmation only if it passes BOTH filters:
#   1. Title: mentions origin/certification and does NOT mention producer, country,
#      criterion, etc.
#   2. Content: at least 80% of its values are yes/no.

CONFIRMATION_YES_RE = re.compile(r"ORIGIN|ORIGEN|CERTIF|USMCA|T-?MEC|ELIGIB")
CONFIRMATION_NO_RE = re.compile(r"PRODUC|COUNTRY|PA[IÍ]S|CRITERI|INDICATOR|METHOD|M[EÉ]TODO")
YES_VALUES = {"YES", "SI", "SÍ", "Y"}
NO_VALUES = {"NO", "N"}
YES_NO_VALUES = YES_VALUES | NO_VALUES


# --- Find the row with the table titles ------------------------------------------------

MIN_HEADER_COLUMNS = 3
MIN_HEADER_STANDARD_FIELDS = 2

TITLE_WORD_RE = re.compile(
    r"\b(PART|NUMBER|DESCR\w*|TARIFF|HTS|CLASSIFICATION|CRITERION|CRITERIA|ORIGIN|COUNTRY|"
    r"METHOD|QUALIFICATION|PRODUCER|PREFERENCE|CERTIFICATION|INDICATOR|ACCUMULATION|VALUE|"
    r"LABOR|CONTENT|REQUIREMENT|GOODS?|GOOD\(S\)|USD)\b",
    re.IGNORECASE,
)
NUMBERING_RE = re.compile(r"^\d{1,2}\.?$")          # '7.' , '10.'
PARENTHESES_RE = re.compile(r"^\(.*\)$")            # '(NC,TV, TS, MI, NP)'
MAX_COLUMN_TITLE_LENGTH = 60


# --- Where a table ends ----------------------------------------------------------------
# (expression, category saved in sheets.table_end)

TABLE_END_REFERS_TO_OTHER_SHEET = "refers_to_other_sheet"
END_OF_SHEET = "end_of_sheet"

TABLE_END_MARKS = [
    (re.compile(r"I\s+CERTIFY", re.IGNORECASE), "certification_statement"),
    (re.compile(r"SEE\s+ATTACHED", re.IGNORECASE), TABLE_END_REFERS_TO_OTHER_SHEET),
    (re.compile(r"TOTAL\s+PARTS", re.IGNORECASE), "total_parts"),
    (re.compile(r"AUTHORIZED\s+SIGNATURE|CERTIFIER\s+NAME", re.IGNORECASE), "signature_area"),
]


# --- Role of the sheet -----------------------------------------------------------------

INSTRUCTION_RE = re.compile(r"INSTRUCTION", re.IGNORECASE)
LONG_TEXT_LENGTH = 150
MIN_LONG_CELLS_INSTRUCTIONS = 5

# "Non-originating" signals in the text above the table and in the sheet name.
INELIGIBLE_RE = re.compile(
    r"NON[\s\-_]*ORIGINATING|IN[\s\-_]*ELIGIBLE|NOT[\s\-_]*ELIGIBLE|NON[\s\-_]*ELIGIBLE",
    re.IGNORECASE,
)
# File name ending in -NE (before the '(SUPPLIER)' that was added when organizing).
FILE_NE_RE = re.compile(r"-NE\s*(\(|$)", re.IGNORECASE)
TITLE_ROWS_WITHOUT_TABLE = 10

# State of a sheet (sheets.state).
STATE_WITH_DATA = "with_data"
STATE_IGNORED = "ignored"
STATE_NO_TABLE = "no_table"
STATE_EMPTY = "empty"
STATE_REFERS_TO_OTHER_SHEET = "refers_to_other_sheet"

# Codes of sheets.detection_criteria
DETECTION_SHEET_NAME_SAYS_INSTRUCTIONS = "sheet_name_says_instructions"
DETECTION_CONTENT_SAYS_INSTRUCTIONS = "content_says_instructions"
DETECTION_LONG_TEXT = "many_long_text_cells"
DETECTION_EXPORTER = "has_exporter_block"
DETECTION_TITLES = "recognized_column_titles"
DETECTION_TITLE_NON_ORIGINATING = "title_says_non_originating"
DETECTION_SHEET_INELIGIBLE = "sheet_name_says_ineligible"
DETECTION_FILE_NE = "file_ends_in_ne"


# --- Shape of the values (level 2: recognize a column by its content) ------------------

HTS_RE = re.compile(r"^\d{4}(\.?\d{2}){1,3}$")
CRITERIA = {"A", "B", "C", "D", "E", "NE"}
ORIGINATING_CRITERIA = {"A", "B", "C", "D", "E"}
NON_ORIGINATING_CRITERION = "NE"
MIN_CONTENT_SHARE = 0.80
MAX_CATEGORY_VALUES = 10


def normalize_hts(text):
    """'8708.30' -> '870830'. If it does not have a tariff-code shape, returns None."""
    text = (text or "").strip()
    if not HTS_RE.match(text):
        return None
    return re.sub(r"\D", "", text)


def normalize_part(text):
    """'3736x908R' -> '3736X908R' (uppercase, no spaces), to compare across sheets."""
    return re.sub(r"\s", "", (text or "").upper())


def looks_like_code(text):
    """Shape of a part number: has some digit, is short and has almost no spaces.

    '3264N118R', 'A 3222X2208', 'EMPC01' -> yes.   'TRUCK/TRACTOR BRAKE PARTS' -> no.
    """
    if not text:
        return False
    text = text.strip()
    return (
        any(c.isdigit() for c in text)
        and len(text) <= 30
        and text.count(" ") <= 2
    )
