"""Text patterns: labels (NAME, ADDRESS...), section titles, references and values.

Everything that depends on "how the text is written" lives here, so it can be adjusted
without touching the reading logic. The patterns match the English text of the
certificate template, so they are not translated.
"""
import re

# Fields extracted for the exporter, in the order they are saved.
FIELDS = ["name", "address", "country", "phone", "email", "tax_id"]

# Reading limits of a block (Rule 2).
MAX_TEXT_ROWS = 7
MAX_CONSECUTIVE_EMPTY_ROWS = 3

# A section title is short text; long texts are instructions or legends.
MAX_TITLE_LENGTH = 90


# --- Labels inside a block (Rule 4) ----------------------------------------------------

LABEL_RE = re.compile(
    r"""
    ^\s*
    (?P<label>
        name
      | address
      | country
      | e-?mail
      | (?:tele)?phone (?:\s+numbers?)?
      | tax \s+ identification \s+ number
    )\b
    (?P<colon>\s*:)?
    \s*
    (?P<rest>.*)$
    """,
    re.IGNORECASE | re.VERBOSE | re.DOTALL,
)


def field_from_label(label):
    """Translate the text of a label into the name of the field that stores its value."""
    label = label.lower()
    if label.startswith("name"):
        return "name"
    if label.startswith("address"):
        return "address"
    if label.startswith("country"):
        return "country"
    if "mail" in label:
        return "email"
    if "phone" in label:
        return "phone"
    return "tax_id"


def detect_label(text):
    """Check whether a cell is a label.

    Returns None if it is not. If it is, returns (field, value):
      - "EMAIL"                   -> ("email", None)   the value is in another cell
      - "EMAIL:"                  -> ("email", None)
      - "EMAIL: juan@mail.com"    -> ("email", "juan@mail.com")

    For the value to count as part of the same cell it must come after ':'.
    This way a text like "COUNTRY CLUB DRIVE" (a street) is not mistaken for the COUNTRY label.
    """
    match = LABEL_RE.match(text)
    if match is None:
        return None

    rest = match.group("rest").strip()
    has_colon = match.group("colon") is not None
    if rest and not has_colon:
        return None

    field = field_from_label(match.group("label"))
    return field, (rest or None)


# --- Section titles (Rules 1 and 2) ----------------------------------------------------

SECTION_WORD_RE = re.compile(
    r"\b(certifier|exporter|importer|producer|blanket\s+period|certified\s+by)\b",
    re.IGNORECASE,
)

REFERENCE_RE = re.compile(
    r"same\s+as\s+(?:the\s+)?(?P<role>certifier|exporter|producer|importer)",
    re.IGNORECASE,
)


def is_section_title(text):
    """Short text that names a section (EXPORTER, PRODUCER, BLANKET PERIOD...).

    A label (NAME, EMAIL...) or a reference ("SAME AS CERTIFIER") does not count as a title.
    """
    return (
        len(text) < MAX_TITLE_LENGTH
        and SECTION_WORD_RE.search(text) is not None
        and detect_label(text) is None
        and REFERENCE_RE.search(text) is None
    )


def is_role_title(text, role):
    """Title of a role's section: mentions the role and the word NAME.

    Examples: "1. EXPORTER NAME, ADDRESS AND EMAIL", "2. CERTIFIER NAME, ADDRESS, PHONE, AND EMAIL".
    """
    return (
        len(text) < MAX_TITLE_LENGTH
        and re.search(rf"\b{role}\b", text, re.IGNORECASE) is not None
        and re.search(r"\bname\b", text, re.IGNORECASE) is not None
    )


def find_reference(text):
    """If the text says 'SAME AS <ROLE>', return the role in lowercase. Otherwise None."""
    match = REFERENCE_RE.search(text)
    if match is None:
        return None
    return match.group("role").lower()


# --- Recognize a line without a label by its shape (Rule 8) ----------------------------

COUNTRIES = {
    "US", "USA", "U.S.A.", "UNITED STATES", "UNITED STATES OF AMERICA",
    "MX", "MEX", "MEXICO", "MÉXICO",
    "CA", "CAN", "CANADA", "CANADÁ",
}

ONLY_PHONE_RE = re.compile(r"^[\d\s\-\.\(\)\+/]+$")
TAX_PREFIX_RE = re.compile(r"^\s*tax\s+identification\s+number\s*:?\s*", re.IGNORECASE)
SIGNATURE_PHONE_LABEL_RE = re.compile(r"(?:tele)?phone\s+numbers?", re.IGNORECASE)


def count_digits(text):
    return sum(character.isdigit() for character in text)


def is_email(text):
    return "@" in text


def is_tax(text):
    return "tax" in text.lower()


def is_country(text):
    return text.strip().upper() in COUNTRIES


def is_phone(text):
    return ONLY_PHONE_RE.match(text.strip()) is not None and count_digits(text) >= 7


def remove_tax_prefix(text):
    """'TAX IDENTIFICATION NUMBER: 38-1845133' -> '38-1845133'."""
    return TAX_PREFIX_RE.sub("", text).strip() or text


# --- Compare whether two blocks belong to the same company -----------------------------

# How far from the "TELEPHONE NUMBER(S)" label the number is searched (signature section).
SIGNATURE_PHONE_DISTANCE = 3


def normalize_name(text):
    """'NUCOR STEEL MEMPHIS ,INC' -> 'NUCORSTEELMEMPHISINC' (no case, spaces or punctuation)."""
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def normalize_email(text):
    return text.strip().lower()


def normalize_tax(text):
    """'55-079-7902' -> '550797902' (only digits and letters)."""
    return re.sub(r"[^A-Z0-9]", "", text.upper())
