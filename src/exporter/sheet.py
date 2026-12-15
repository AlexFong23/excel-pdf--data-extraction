"""Representation of an Excel sheet as a set of cells with text."""
from openpyxl.utils import get_column_letter
import pandas as pd


def cell_address(row, column):
    """(8, 2) -> 'B8'."""
    return f"{get_column_letter(column)}{row}"


class Sheet:
    """Cells with text from a sheet. Rows and columns start at 1, as in Excel."""

    def __init__(self, name, cells):
        self.name = name
        self.cells = cells  # {(row, column): text}

    @classmethod
    def from_dataframe(cls, name, df):
        cells = {}
        for i in range(len(df)):
            for j in range(df.shape[1]):
                value = df.iat[i, j]
                if pd.isna(value):
                    continue
                text = str(value).strip()
                if text:
                    cells[(i + 1, j + 1)] = text
        return cls(name, cells)

    def text(self, row, column):
        return self.cells.get((row, column))

    def row(self, row_number, from_column=1, to_column=None):
        """Cells with text in a row, left to right: [(column, text), ...]."""
        columns = sorted(
            column
            for (row, column) in self.cells
            if row == row_number
            and column >= from_column
            and (to_column is None or column <= to_column)
        )
        return [(column, self.cells[(row_number, column)]) for column in columns]

    def walk(self):
        """All cells in reading order: row by row, left to right."""
        for (row, column) in sorted(self.cells):
            yield row, column, self.cells[(row, column)]
