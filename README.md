# USMCA Certificate of Origin Extraction

**Turns supplier certificates of origin (Excel files and scanned PDFs) into one clean, reviewable parts database, with every decision traceable.**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![AWS Bedrock](https://img.shields.io/badge/AWS-Bedrock-FF9900?logo=amazonaws&logoColor=white)
![PaddleOCR](https://img.shields.io/badge/OCR-PaddleOCR-0062B0)
![Streamlit](https://img.shields.io/badge/HITL-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![Status](https://img.shields.io/badge/status-working%20prototype-brightgreen)

## At a glance

- **2,049 parts** extracted from **44 Excel certificates** (20 suppliers, different templates) in about 10 seconds.
- **Scanned PDFs:** OCR and a vision LLM read each page independently and are cross-checked. On a hand-validated set the combined pipeline accepted **0 wrong values without review**.
- **85% of rows accepted automatically** in production; a person only reviews where the two readers disagree (73 items reviewed in 43 minutes).
- **Less than US$1** in total cloud cost.

## The problem

A foreign-trade team must keep, for every supplier part, its **tariff code (HTS)**, **origin criterion** and **country of origin**, taken from USMCA certificates. Suppliers send them in their own formats: Excel files with different layouts, and scanned PDFs that are rotated, low quality or split across pages. Doing this by hand is slow and error-prone.

## How it works

```mermaid
flowchart LR
    A[Excel certificates] --> B[Template-free table reader<br/>columns mapped by name or content]
    C[Scanned PDFs] --> D[Straighten page<br/>PaddleOCR + layout rules]
    C --> E[Vision LLM<br/>Amazon Nova 2 Lite]
    D --> F{Field-by-field<br/>consensus + business rules}
    E --> F
    F -->|"agree"| G[(Parts database)]
    F -->|"disagree, rule broken or 30% random sample"| H[Human review app]
    H --> G
    B --> G
```

## Phase 1: Excel certificates (done)

No template per supplier: the reader finds the table in each sheet, maps each column to a field and decides the status of each part.

| Result | |
|---|---|
| Certificates / suppliers | 44 files / 20 suppliers |
| Parts extracted | 2,049 (1,886 originating, 131 non-originating, 28 flagged for review) |
| Columns mapped | 492: 485 by exact title, 5 by approximate title (typos), 2 by their content |
| Run time | about 10 seconds |

Every decision is kept with its evidence (which column, why, which row ended the table), so a reviewer can check any value.

## Phase 2: Scanned PDFs (working prototype)

### Choosing the engines

Measured on **10 hand-validated pages** (95 parts, 380 critical fields), split into development pages (to choose) and holdout pages (to confirm once).

**OCR engines** (all part fields):

| Engine | Fields correct | Speed | Decision |
|---|---|---|---|
| Tesseract | 91% | 1x | baseline |
| **PaddleOCR** | **97%** | about 6x slower | **chosen** |

**Vision LLMs on Amazon Bedrock** (critical fields: part number, HTS, criterion, country):

| Model | Fields correct | Seconds / page | Cost (10 pages) | Notes |
|---|---|---|---|---|
| **Amazon Nova 2 Lite** | **98.9%** | **5.3** | **US$0.03** | **chosen** |
| Amazon Nova Pro | 84.2% | 8.2 | n/a | misread several part numbers |
| Qwen3-VL 235B | 81.8% | 12.5 | US$0.04 | returned an empty table for a 37-row page |

Each reader is good alone, but they fail in **different** places (the LLM confuses J/I and 6/G; the OCR misses tables with unusual headers). That is why they are combined.

### Production run (26 scanned pages)

| | Rows |
|---|---|
| Found | 180 |
| **Accepted automatically** (both readers agree, rules pass) | **153 (85%)** |
| Random spot-check of accepted rows (30%) | 46 checked, **0 errors** |
| Sent to review (disagreement) | 27 |

How the 27 disagreements were resolved by the reviewer: OCR right in 18, vision LLM right in 2 (it recovered a table the OCR missed), 2 came from a cropping bug already identified, and 5 were not parts (table titles, "see attached" notes).

### Human-in-the-loop review app

A local app (data never leaves the computer) shows why each item was flagged, both readings and the real row of the page. One click copies reading A or B, which can still be edited before confirming. Every confirmation is logged.

![Review app](docs/images/hitl_review_app.png)
*Review app with demo data (fictional supplier). The interface is in Spanish for the review team.*

## Engineering choices

- **Consensus of independent readers:** the LLM only sees the image, never the OCR text, so their errors do not correlate.
- **Business rules on the result, not on the layout:** HTS must have 6, 8 or 10 digits, criterion A to E, a valid ISO country. Safe fixes (a digit `8` in the criterion column becomes `B`) are applied and logged.
- **Honest evaluation:** development / holdout split, character error rate on part numbers, and a "silent error" count (wrong values accepted without review).
- **Cheap to rerun:** OCR readings and model answers are cached, so changing a rule costs nothing.
- **Secure by default:** client data never goes to git; the AWS key lives outside the repository with permission only to call models; Bedrock does not use prompts to train models.

## Known limitations and next steps

- Two bugs already identified: a re-read crop that cuts the first letter (`W` read as `N`) and table headers on a grey background. Plus a rule to drop non-part rows automatically.
- Turn the review app into the interface of a **SQLite database** (supplier → document → page navigation, edit history, search).
- Digital PDFs, linking duplicate documents, and agents to route each document to the right extractor.

## Repository structure

```
notebooks/   00 data preparation · 01 Excel · 02 PDF inventory · 03 scanned OCR
             04 OCR vs vision models · 05 scanned production run + review
src/
  common/ exporter/ parts/    phase 1: Excel tables, columns, status
  pdf_inventory/              digital vs scanned pages
  scanned/                    page straightening, OCR, layout rules
  vision/                     Bedrock client, consensus, evaluation, review queue
  review_app/                 human-in-the-loop app (Streamlit)
data/ output/                 NOT in git (client data)
```

## Getting started

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
sudo apt install tesseract-ocr        # used to find the page orientation
nbstripout --install                  # notebooks are saved without results
```

Put the certificates in `data/CO_SUPPLIERS/` (one folder per supplier) and run the notebooks in order. Notebooks 04 and 05 need an AWS profile named `extraccion-co` with access to Amazon Bedrock. The review app runs with `streamlit run src/review_app/app.py`.

The certificates belong to the company and are never pushed to git. See [CONTRIBUTING.md](CONTRIBUTING.md) for the team workflow.
