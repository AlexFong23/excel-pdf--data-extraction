# Extraction of USMCA certificates of origin

Extracts the data from the USMCA (T-MEC) certificates of origin of the suppliers:
the **exporter** and **all the parts**, originating and non-originating, keeping every
decision with its evidence so it can be reviewed.

| Phase | Status |
|---|---|
| 1. Certificates in Excel | Done |
| 2. Certificates in PDF (digital and scanned) | In development |

## How it is organized

```
.
├── notebooks/            run in order; each one explains what it does
│   ├── 00_data_preparation.ipynb     working copy, inventory, duplicates
│   └── 01_excel_extraction.ipynb     exporter and parts of the Excel files
├── src/                  the code used by the notebooks
│   ├── common/           files and identifiers (shared)
│   ├── exporter/         exporter data (header)
│   └── parts/            parts, columns, status
├── docs/                 decisions and context
├── data/                 NOT in git: certificates (see below)
└── output/               NOT in git: generated Excel files
```

## The data is not in git

The repository only holds the code. The certificates belong to the company and are shared
through its own folder, not through git. Each person needs to:

1. Copy the certificates to `data/CO_SUPPLIERS/` (one folder per supplier), or leave the
   original `CO PROVEEDORES/` folder in the project root so notebook 00 makes the copy.
2. Run the notebooks. The results are generated in their own `output/`.

With the same certificates and the same code, everyone gets the same result.

## Getting started

```bash
git clone <repository-url>
cd <folder>

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

nbstripout --install               # only once: notebooks are saved without results
jupyter lab                        # or open the folder in VS Code
```

Then run the notebooks in order (*Run All*): first `00`, then `01`.
The Excel extraction takes about 10 seconds.

## Working as a team

See [CONTRIBUTING.md](CONTRIBUTING.md).
