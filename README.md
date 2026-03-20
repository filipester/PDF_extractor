## U-Bolt Production Order Generator

A Python desktop tool that automates the generation of manufacturing production orders for u-bolts, replacing a manual Excel process.

### The Problem

Our ERP system does not generate production orders for u-bolt manufacturing. Orders were being built manually in Excel — a slow, error-prone process that required looking up cut lengths and organizing items by gauge and model.

### What It Does

* Reads packing list or order estimate PDFs
* Extracts u-bolt descriptions and quantities using regex
* Calculates cut lengths based on a reference Excel database
* Generates a formatted PDF with three copies (cutting, bending, and inspection)
* Processes multiple PDFs in batch

### Technologies

* `pdfplumber` — PDF text extraction
* `pandas` — data processing and Excel integration
* `reportlab` — PDF generation
* `PyInstaller` — bundled as a standalone executable for non-technical users

### Notes
The regex patterns and cut length calculations are specific to our factory's part numbering system, but the architecture is straightforward to adapt for other use cases.