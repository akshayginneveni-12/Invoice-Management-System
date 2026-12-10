# Invoice Management System

A Python command-line invoice manager with JSON persistence, exact decimal calculations, payment tracking, reports, and CSV/Excel/PDF exports.

## Features
- Create, view, search, update and delete invoices.
- Customer contact details, invoice date and due date.
- Quantity, unit rate, discount percentage and configurable tax percentage.
- Subtotal, discount, tax, grand total, amount paid and outstanding balance.
- Automatic payment status: Unpaid, Partially Paid or Paid.
- JSON storage with decimal strings, strict validation, atomic saves and backups.
- Summary reports, overdue invoices, filtering and sorting.
- Manual backup and validated restore.
- CSV and Excel export for all invoices; PDF export for an individual invoice.
- Automated unit tests and migration of the earlier six-field invoice JSON format.

> Tax is configurable, not a statutory tax-compliance engine. Verify applicable tax rules and invoice wording before using generated invoices for statutory purposes.

## Requirements
- Python 3.10+
- Dependencies in `requirements.txt` for Excel/PDF exports.

## Setup
```bash
python -m venv .venv
```
Windows: `.venv\\Scripts\\activate`
macOS/Linux: `source .venv/bin/activate`

```bash
pip install -r requirements.txt
python main.py
```

Invoice data is stored locally in `invoices.json`; backups and exports go into their respective folders. Copy `company.example.json` to `company.json` to customize the PDF heading. The private `company.json`, invoice data, backups and exports are ignored by Git.

## Tests
```bash
python -m unittest discover -s tests -v
```

## Project structure
- `main.py` — application entry point
- `invoice_app/core.py` — calculations, validation and JSON storage
- `invoice_app/cli.py` — interactive terminal interface
- `invoice_app/exporters.py` — CSV, Excel and PDF exporters
- `tests/` — automated tests

## Safety
Make a separate copy of any existing `invoices.json` before running the upgraded application. Never commit real customer data, private company details, backups or exports.
