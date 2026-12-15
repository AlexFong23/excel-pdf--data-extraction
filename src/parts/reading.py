"""Open an Excel file and turn each sheet into a Sheet object (cells with text)."""
import datetime as dt

import pandas as pd

from exporter.sheet import Sheet


def text_of_value(value):
    """Convert a cell value to text as it looks in Excel.

    870830.0 -> '870830'   (integers stored as numbers do not carry '.0')
    141.3009 -> '141.3009'
    date     -> '2026-01-01'
    """
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (dt.datetime, pd.Timestamp)):
        return value.strftime("%Y-%m-%d")
    return str(value).strip()


def load_sheets(path):
    """Read all the sheets of the file. Returns a list of Sheet, in file order.

    Only cells with text are kept, so a sheet with a million empty rows
    (like the PACIFIC SUD one) does not become slow.
    """
    sheets = []
    for name, df in pd.read_excel(path, sheet_name=None, header=None, dtype=object).items():
        cells = {}
        stacked = df.stack()  # only non-empty cells: {(row, column): value}
        for (i, j), value in stacked.items():
            text = text_of_value(value)
            if text:
                cells[(int(i) + 1, int(j) + 1)] = text
        sheets.append(Sheet(name, cells))
    return sheets


def last_row(sheet):
    return max((row for row, _ in sheet.cells), default=0)
