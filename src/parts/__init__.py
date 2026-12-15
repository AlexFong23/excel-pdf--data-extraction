"""Extraction of parts tables from USMCA certificates in Excel.

Usage:
    from parts import process_files, save_excel
    tables = process_files(paths, base_folder)
    save_excel(tables, "output/excel/parts_excel.xlsx")

Modules:
    vocabulary   column names, table end marks, signals and all the output codes
    countries    recognize countries (ISO + aliases) and tell if they are in USMCA
    reading      open the Excel and turn each sheet into cells with text
    roles        what each sheet is (instructions, header, table, non-originating)
    columns      find the table titles and decide what each column is
    rows         where the data starts/ends and what type each row is
    status       originating / non_originating / review, and shape alerts
    consolidate  compare sheets of the same file that repeat parts
    output       column order, keywords for empty values, unique ids, save
    extractor    puts everything together
"""
from parts.extractor import extract_file, process_files
from parts.output import save_excel

__all__ = ["extract_file", "process_files", "save_excel"]
