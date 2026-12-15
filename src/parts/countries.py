"""Recognize countries written in many ways and tell whether they are in USMCA.

Uses the official ISO 3166 list (pycountry package) plus common English and Spanish aliases.
A cell may contain several countries ('TW US', 'CA, US'); each one is checked.
The Spanish aliases are not translated: they match text found in the certificates.
"""
import re

import pycountry

USMCA_COUNTRIES = {"US", "MX", "CA"}

ALIASES = {
    # USMCA
    "USA": "US", "UNITED STATES": "US", "UNITED STATES OF AMERICA": "US",
    "ESTADOS UNIDOS": "US", "EUA": "US", "EEUU": "US",
    "MEXICO": "MX", "MÉXICO": "MX",
    "CANADA": "CA", "CANADÁ": "CA",
    # Names that pycountry writes differently
    "TAIWAN": "TW", "TAIWÁN": "TW",
    "KOREA": "KR", "SOUTH KOREA": "KR", "COREA": "KR", "COREA DEL SUR": "KR",
    "TURKEY": "TR", "TURQUIA": "TR", "TURQUÍA": "TR",
    "VIETNAM": "VN", "RUSSIA": "RU", "UK": "GB", "ENGLAND": "GB",
    # Spanish
    "JAPON": "JP", "JAPÓN": "JP", "ALEMANIA": "DE", "TAILANDIA": "TH", "ITALIA": "IT",
    "BRASIL": "BR", "SUIZA": "CH", "ESPAÑA": "ES", "FRANCIA": "FR", "REINO UNIDO": "GB",
}

SEPARATORS_RE = re.compile(r"[,;/&|]+|\s+Y\s+|\s+AND\s+")


def country_code(text):
    """'Thailand' -> 'TH', 'U.S.A.' -> 'US', 'Not Found' -> None."""
    clean = " ".join(text.replace(".", "").upper().split())
    if not clean or clean.isdigit():
        return None
    if clean in ALIASES:
        return ALIASES[clean]
    try:
        return pycountry.countries.lookup(clean).alpha_2
    except LookupError:
        return None


def read_countries(text):
    """Return (recognized codes, pieces not recognized).

    'TW US'     -> (['TW', 'US'], [])
    'Thailand'  -> (['TH'], [])
    'Not Found' -> ([], ['Not Found'])
    """
    text = (text or "").strip()
    if not text:
        return [], []
    whole = country_code(text)
    if whole:
        return [whole], []

    codes, not_recognized = [], []
    for piece in SEPARATORS_RE.split(text.upper()):
        piece = piece.strip()
        if not piece:
            continue
        code = country_code(piece)
        if code:
            codes.append(code)
            continue
        # 'TW US': only counts if ALL the words are countries (avoids 'MADE IN USA' -> India).
        words = [country_code(p) for p in piece.split()]
        if len(words) > 1 and all(words):
            codes.extend(words)
        else:
            not_recognized.append(piece)
    return codes, not_recognized


def is_country(text):
    codes, not_recognized = read_countries(text)
    return bool(codes) and not not_recognized


def outside_usmca(codes):
    return [c for c in codes if c not in USMCA_COUNTRIES]
