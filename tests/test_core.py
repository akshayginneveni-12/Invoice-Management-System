import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from invoice_app.core import InvoiceStore, calculate_invoice, new_invoice, validate_invoice, invoice_to_json


class CalculationTests(unittest.TestCase):
    def test_basic_total(self):
        result = calculate_invoice(3, Decimal("10.00"), Decimal("10"), Decimal("18"))
        self.assertEqual(result["subtotal"], Decimal("30.00"))
        self.assertEqual(result["discount_amount"], Decimal("3.00"))
        self.assertEqual(result["tax_amount"], Decimal("4.86"))
        self.assertEqual(result["total"], Decimal("31.86"))

    def test_round_half_up(self):
        result = calculate_invoice(1, Decimal("1.01"), Decimal("50"), Decimal("0"))
        self.assertEqual(result["discount_amount"], Decimal("0.51"))

    def test_rate_rejects_more_than_two_decimal_places(self):
        with self.assertRaises(ValueError): calculate_invoice(1, Decimal("1.005"))

    def test_invalid_bounds(self):
        with self.assertRaises(ValueError): calculate_invoice(0, Decimal("2"))
        with self.assertRaises(ValueError): calculate_invoice(1, Decimal("-1"))
        with self.assertRaises(ValueError): calculate_invoice(1, Decimal("2"), Decimal("101"))

    def test_payment_status(self):
        inv = new_invoice(1, "A", "B", 2, Decimal("10"), amount_paid=Decimal("5"))
        self.assertEqual(inv["payment_status"], "Partially Paid")
        self.assertEqual(inv["balance"], Decimal("15.00"))

    def test_payment_must_use_cents(self):
        with self.assertRaises(ValueError): new_invoice(1, "A", "B", 1, Decimal("2"), amount_paid=Decimal("0.001"))

    def test_due_date_order(self):
        with self.assertRaises(ValueError): new_invoice(1, "A", "B", 1, Decimal("1"), invoice_date="2026-12-10", due_date="2026-12-09")


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.path = root / "data" / "invoices.json"
        self.store = InvoiceStore(self.path, root / "backups")

    def tearDown(self): self.temp.cleanup()

    def test_missing_file(self): self.assertEqual(self.store.load(), [])

    def test_round_trip_exact_money_text(self):
        record = new_invoice(1, "A", "B", 3, Decimal("0.10"), tax_percent=Decimal("18"))
        self.store.save([record])
        raw = json.loads(self.path.read_text())
        self.assertEqual(raw[0]["rate"], "0.10")
        loaded = self.store.load()
        self.assertEqual(loaded[0]["total"], record["total"])

    def test_duplicate_ids_rejected(self):
        record = new_invoice(1, "A", "B", 1, Decimal("2"))
        with self.assertRaises(ValueError): self.store.save([record, dict(record)])

    def test_corrupt_json_backed_up_and_preserved(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{bad json")
        before = self.path.read_bytes()
        with self.assertRaises(ValueError): self.store.load()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(list((self.path.parent.parent / "backups").glob("*.bak")))

    def test_legacy_six_field_invoice_is_migrated(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        legacy = [{"invoice_id": 7, "customer_name": "Legacy Customer", "description": "Old item",
                   "quantity": 2, "rate": 12.5, "total": 25.0}]
        self.path.write_text(json.dumps(legacy))
        loaded = self.store.load()
        self.assertEqual(loaded[0]["invoice_id"], 7)
        self.assertEqual(loaded[0]["total"], Decimal("25.00"))
        self.assertEqual(loaded[0]["payment_status"], "Unpaid")

    def test_unexpected_fields_rejected(self):
        record = new_invoice(1, "A", "B", 1, Decimal("2"))
        record["extra"] = "not allowed"
        self.assertIsNotNone(validate_invoice(record))

    def test_atomic_save_leaves_valid_json(self):
        record = new_invoice(1, "A", "B", 1, Decimal("2"))
        self.store.save([record])
        self.assertEqual(len(self.store.load()), 1)
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_manual_backup_and_restore(self):
        first = new_invoice(1, "First", "Item", 1, Decimal("2"))
        self.store.save([first])
        backup = self.store.backup("manual")
        second = new_invoice(2, "Second", "Item", 1, Decimal("3"))
        self.store.save([second])
        restored = self.store.restore_backup(backup)
        self.assertEqual([item["invoice_id"] for item in restored], [1])
        self.assertTrue(list((self.path.parent.parent / "backups").glob("*before-restore*.bak")))

    def test_extreme_decimal_file_is_rejected_safely(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text('[{"rate": 1e999999999}]')
        before = self.path.read_bytes()
        with self.assertRaises(ValueError): self.store.load()
        self.assertEqual(self.path.read_bytes(), before)

    def test_backup_cleans_partial_file_if_metadata_copy_fails(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("broken")
        with patch("invoice_app.core.shutil.copystat", side_effect=OSError("metadata failure")):
            self.assertIsNone(self.store.backup())
        self.assertEqual(list((self.path.parent.parent / "backups").glob("*.bak")), [])

    def test_failed_atomic_replace_keeps_previous_file_and_cleans_temp(self):
        old = new_invoice(1, "Old", "Record", 1, Decimal("4"))
        self.store.save([old])
        before = self.path.read_bytes()
        new = new_invoice(2, "New", "Record", 1, Decimal("8"))
        with patch("invoice_app.core.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError): self.store.save([new])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])


if __name__ == "__main__": unittest.main()
