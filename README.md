# Production Order (OP) Generator

A Python tool that turns sales-order and packing-list PDFs into printable production orders
("OPs") for a metal-fastener factory's shop floor. It runs as a standalone Windows executable
used by non-technical operators.

![Consolidated OP for rocker pins](docs/op_pino_balanca.png)

## The problem

The factory's ERP does not generate production orders for several machined-part lines
(u-bolts, center pins, rocker pins). OPs were assembled by hand in spreadsheets: reading each
order, looking up the cut length of every item, grouping by gauge/model, and writing out the
process steps. Slow, and a wrong cut length means scrapped steel.

## What it does

- Reads every order PDF dropped into its folder — both the *sales order* and the *packing list*
  layouts the ERP exports — and extracts client, order number and line items.
- Detects which part family each line belongs to and looks up its cut length and machining
  specs in a reference database (plain CSV, editable by hand).
- Generates a formatted OP PDF per order and family, with one copy ("via") per shop-floor station
  and a checklist of operations — or, for families produced in batches, a single **consolidated
  OP** across all orders plus an order→client→quantity report for traceability.
- Never silently drops an item: anything it can't resolve is printed in an **"Avisos:" (warnings)
  box on the OP itself**, so the operator sees it on paper, not just in a console nobody reads.

## Design highlights

- **Config-driven families.** Each part family is one `FamilyConfig` entry in
  [`op_families.py`](op_families.py): match keywords, reference file, a `process_fn`, table
  columns, grouping, operations per copy, output naming. The PDF/report building in
  [`op_common.py`](op_common.py) is family-agnostic. Adding a family is adding a config, not
  copy-pasting a script (which is how the project started — see the git history).
- **Lookup by product code, not by parsing descriptions.** ERP descriptions are inconsistent
  (brand tokens move around, units are optional, suffixes vary), so every family resolves items
  by product code first. U-bolts additionally fall back to parsing the description against a
  dimension "recipe" table and **auto-register** the result back into the code table (with a
  dated log), so a new SKU with a known geometry works immediately without anyone editing the
  database first.
- **Explicit "not confirmed yet" state.** Reference rows carry a `status`
  (`confirmado`/`pendente`). Unconfirmed items are excluded and flagged instead of being
  produced with a guessed dimension — the database is meant to grow incrementally and safely.
- **Batch production safety.** Consolidated OPs get a persistent sequential number and a history
  of which orders went into which OP; re-processing an old order (or the same order as two
  different PDFs) is detected and flagged instead of doubling production.
- **Shop-floor packaging.** Built with PyInstaller in *onedir* mode with unused pandas extras
  excluded ([`extractor_ops.spec`](extractor_ops.spec)), for fast startup.

## Try it

The [`exemplo/`](exemplo/) folder has a **fictitious** dataset (invented clients, product codes
and dimensions — real factory data is not part of this repository) that exercises every path:
lookup hits, an auto-registered u-bolt, unknown and `pendente` codes, an uncalibrated gauge,
and a rocker pin ordered in two orders that gets summed in the consolidated OP.

```bash
pip install pdfplumber pandas reportlab
python extractor_ops.py exemplo
```

OPs are written to `exemplo/OPs de */`. The run also updates the example database (the
auto-registered code, the OP counter and order history) — `git checkout exemplo/` and delete
`exemplo/Base de dados/*.txt` to reset it.

![U-bolt OP with warnings](docs/op_grampo.png)

Without an argument (as the shop-floor `.exe` runs) it processes the PDFs next to the script /
executable, with the reference database in `Base de dados/` beside it.

## Project layout

| Path | Purpose |
| --- | --- |
| `extractor_ops.py` | Entrypoint: finds PDFs, extracts them once, runs every registered family |
| `op_families.py` | Family registry (`FamilyConfig`) and per-family processing |
| `op_common.py` | PDF text extraction (regex) and family-agnostic report building (reportlab) |
| `criar_base_de_usinados.ipynb` | Builds/refreshes the reference CSVs from the ERP product export (not included) |
| `extractor_ops.spec` | PyInstaller build (`pyinstaller extractor_ops.spec` → `dist/extractor_ops/`) |
| `exemplo/` | Fictitious demo data; `gerar_pdfs_exemplo.py` regenerates its input PDFs, `gerar_imagens_readme.py` the screenshots in `docs/` |

## Stack

`pdfplumber` (text extraction) · `pandas` (lookup/consolidation) · `reportlab` (PDF output) ·
`PyInstaller` (Windows executable)

User-facing output is in Portuguese, as used on the shop floor. The extraction regexes encode
this ERP's specific layouts, but the family/config architecture is straightforward to adapt.
