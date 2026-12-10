import csv
import tempfile
import unittest
from pathlib import Path
from decimal import Decimal
from invoice_app.core import new_invoice
from invoice_app.exporters import export_csv, export_excel, export_pdf


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.invoice = new_invoice(5, "A & B", "Consulting <service>", 2, Decimal("10.50"), tax_percent=Decimal("18"))

    def tearDown(self):
        self.temp.cleanup()

    def test_csv_export(self):
        path = export_csv([self.invoice], self.root / "invoices.csv")
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["invoice_id"], "5")
        self.assertEqual(rows[0]["total"], "24.78")

    def test_excel_export(self):
        try:
            path = export_excel([self.invoice], self.root / "invoices.xlsx")
        except RuntimeError:
            self.skipTest("openpyxl is not installed")
        self.assertTrue(path.exists())
        self.assertGreater(path.stat().st_size, 0)

    def test_pdf_export(self):
        try:
            path = export_pdf(self.invoice, self.root / "invoice.pdf", {"name": "A & B"})
        except RuntimeError:
            self.skipTest("reportlab is not installed")
        self.assertTrue(path.exists())
        self.assertGreater(path.stat().st_size, 0)


if __name__ == "__main__": unittest.main()
