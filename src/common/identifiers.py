"""Readable identifiers that say where each piece of data comes from.

Format:
    file_id    CLIENT-KEY-F#             SMX-EXCELL-F1
    sheet_id   file_id + -S#             SMX-EXCELL-F1-S2
    part_id    sheet_id + -R#            SMX-EXCELL-F1-S2-R25

- CLIENT: what comes before ' - ' in the folder name (SMX, SUD).
- KEY:    the first word of the supplier. If two folders of the same client start the
          same way, they are numbered in alphabetical order (MERITOR1, MERITOR2...).
- F#:     number of the file inside its folder, in alphabetical order, counting all
          documents (Excel and PDF) so the number does not change when PDFs are added.
- S#:     number of the sheet, in tab order.
- R#:     Excel row.

Keys are computed with ALL the folders under the base folder, not only the ones that
contain Excel files, so they do not change when the PDFs are processed.
"""
from collections import defaultdict
from pathlib import Path
import re

CLIENT_SEPARATOR = " - "
UNKNOWN_CLIENT = "NO_CLIENT"
IGNORED_WORDS = {"THE", "EL", "LA", "LOS", "LAS"}   # articles at the start of supplier names


def split_folder(folder_name):
    """'SMX - EXCELL STAMPING' -> ('SMX', 'EXCELL STAMPING')."""
    if CLIENT_SEPARATOR in folder_name:
        client, supplier = folder_name.split(CLIENT_SEPARATOR, 1)
        return clean(client) or UNKNOWN_CLIENT, supplier
    return UNKNOWN_CLIENT, folder_name


def clean(text):
    """Uppercase, letters and digits only."""
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def first_word(supplier):
    """'THE DEFIANCE STAMPING CO' -> 'DEFIANCE' (articles are skipped)."""
    words = re.findall(r"[A-Z0-9]+", supplier.upper())
    for word in words:
        if word not in IGNORED_WORDS:
            return word
    return "FOLDER"


def folder_keys(folder_names):
    """{folder name: 'CLIENT-KEY'} for a list of folder names."""
    groups = defaultdict(list)
    for name in sorted(set(folder_names)):
        client, supplier = split_folder(name)
        groups[(client, first_word(supplier))].append(name)

    keys = {}
    for (client, word), names in groups.items():
        if len(names) == 1:
            keys[names[0]] = f"{client}-{word}"
            continue
        for number, name in enumerate(names, start=1):
            keys[name] = f"{client}-{word}{number}"
    return keys


def is_document(path):
    """Files that count for numbering (lock files and hidden files are excluded)."""
    return path.is_file() and not path.name.startswith(".")


def file_numbers(folder):
    """{file name: number} for the documents of a folder, in alphabetical order."""
    documents = sorted(p.name for p in Path(folder).iterdir() if is_document(p))
    return {name: number for number, name in enumerate(documents, start=1)}


class Identifiers:
    """Computes file_id for any file under the base folder."""

    def __init__(self, base_folder):
        self.base_folder = Path(base_folder)
        folders = [c.name for c in self.base_folder.iterdir() if c.is_dir()]
        self.keys = folder_keys(folders)
        self._numbers = {}

    def file_id(self, path):
        path = Path(path)
        folder = path.parent
        if folder.name not in self.keys:
            # Folder outside the base: its key is computed on its own.
            self.keys.update(folder_keys([folder.name]))
        if folder not in self._numbers:
            self._numbers[folder] = file_numbers(folder)
        number = self._numbers[folder][path.name]
        return f"{self.keys[folder.name]}-F{number}"


def sheet_id(file_id, sheet_number):
    return f"{file_id}-S{sheet_number}"


def row_id(sheet_id_, row):
    return f"{sheet_id_}-R{row}"
