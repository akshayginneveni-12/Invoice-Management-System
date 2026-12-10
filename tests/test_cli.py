import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal
from invoice_app.cli import InvoiceApp
from invoice_app.core import InvoiceStore, new_invoice


class CliOperationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.app = InvoiceApp(InvoiceStore(root / "invoices.json", root / "backups"))

    def tearDown(self):
        self.temp.cleanup()

    def test_add_invoice_saves(self):
        answers = ["11", "Customer", "Design work", "2", "50.00", "2026-12-10", "2026-12-20", "", "", "", "0", "18", ""]
        with patch("builtins.input", side_effect=answers):
            self.app.add()
        self.assertEqual(len(self.app.invoices), 1)
        self.assertEqual(self.app.invoices[0]["total"], Decimal("118.00"))

    def test_blank_invoice_id_uses_next_available_number(self):
        existing = new_invoice(8, "A", "B", 1, Decimal("10"))
        self.app.commit([existing])
        answers = ["", "Customer", "Design work", "1", "50.00", "2026-12-10", "2026-12-20", "", "", "", "0", "0", ""]
        with patch("builtins.input", side_effect=answers):
            self.app.add()
        self.assertEqual([x["invoice_id"] for x in self.app.invoices], [8, 9])

    def test_payment_updates_balance_and_status(self):
        record = new_invoice(1, "A", "B", 2, Decimal("10"))
        self.app.commit([record])
        with patch("builtins.input", side_effect=["1", "5"]):
            self.app.record_payment()
        self.assertEqual(self.app.invoices[0]["balance"], Decimal("15.00"))
        self.assertEqual(self.app.invoices[0]["payment_status"], "Partially Paid")

    def test_update_invoice_id(self):
        record = new_invoice(1, "A", "B", 1, Decimal("10"))
        self.app.commit([record])
        with patch("builtins.input", side_effect=["1", "1", "2"]):
            self.app.update()
        self.assertEqual(self.app.invoices[0]["invoice_id"], 2)

    def test_delete_requires_confirmation(self):
        record = new_invoice(1, "A", "B", 1, Decimal("10"))
        self.app.commit([record])
        with patch("builtins.input", side_effect=["1", "YES"]):
            self.app.delete()
        self.assertEqual(self.app.invoices, [])

    def test_delete_cancelled_without_confirmation(self):
        record = new_invoice(1, "A", "B", 1, Decimal("10"))
        self.app.commit([record])
        with patch("builtins.input", side_effect=["1", "no"]):
            self.app.delete()
        self.assertEqual(len(self.app.invoices), 1)


if __name__ == "__main__": unittest.main()
