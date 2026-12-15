"""List the documents in the suppliers folder."""
from pathlib import Path

EXCEL_EXTENSIONS = {".xlsx", ".xls"}
PDF_EXTENSIONS = {".pdf"}


def list_documents(base_folder, extensions):
    """Files under base_folder whose REAL extension is in 'extensions'.

    Only the final suffix is checked, because some names look like
    'Reynolds ... Executed.xlsx (SMX - REYNOLDS MACHINE CO INC).pdf', which is a PDF.
    LibreOffice lock files ('.~lock...#') and hidden files are excluded.
    """
    paths = []
    for path in Path(base_folder).rglob("*"):
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() in extensions:
            paths.append(path)
    return sorted(paths)


def list_excel(base_folder):
    return list_documents(base_folder, EXCEL_EXTENSIONS)


def list_pdf(base_folder):
    return list_documents(base_folder, PDF_EXTENSIONS)
