"""Core invoice rules, validation, calculations, and storage."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import date, datetime
from decimal import Decimal, DecimalException, ROUND_HALF_UP
from pathlib import Path
from typing import Any

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
MAX_QUANTITY = 1_000_000
MAX_RATE = Decimal("10000000")
MAX_PERCENT = Decimal("100")
MONEY_KEYS = ("rate", "subtotal", "discount_amount", "tax_amount", "total", "amount_paid", "balance")
REQUIRED_FIELDS = {
    "invoice_id", "customer_name", "description", "quantity", "rate",
    "invoice_date", "due_date", "customer_phone", "customer_email",
    "customer_address", "notes", "discount_percent", "tax_percent",
    "subtotal", "discount_amount", "tax_amount", "total", "amount_paid",
    "balance", "payment_status",
}


def money(value: Any) -> Decimal:
    """Convert supported numeric/text input to a finite Decimal."""
    if isinstance(value, bool):
        raise ValueError("Boolean values are not valid amounts.")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (DecimalException, ValueError, TypeError):
        raise ValueError("Enter a valid amount.") from None
    if not result.is_finite():
        raise ValueError("Amount must be finite.")
    return result


def quantize(value: Decimal) -> Decimal:
    try:
        return value.quantize(CENT, rounding=ROUND_HALF_UP)
    except DecimalException:
        raise ValueError("The amount is outside the supported calculation range.") from None


def money_text(value: Decimal) -> str:
    return format(quantize(value), ".2f")


def parse_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must use YYYY-MM-DD format.") from None


def calculate_invoice(quantity: int, rate: Decimal, discount_percent: Decimal = ZERO,
                       tax_percent: Decimal = ZERO) -> dict[str, Decimal]:
    if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= MAX_QUANTITY:
        raise ValueError(f"Quantity must be between 1 and {MAX_QUANTITY}.")
    rate = money(rate)
    discount_percent = money(discount_percent)
    tax_percent = money(tax_percent)
    if not ZERO <= rate <= MAX_RATE:
        raise ValueError(f"Rate must be between 0 and {MAX_RATE}.")
    if rate != quantize(rate):
        raise ValueError("Rate can have at most 2 decimal places.")
    if not ZERO <= discount_percent <= MAX_PERCENT:
        raise ValueError("Discount percentage must be between 0 and 100.")
    if discount_percent != quantize(discount_percent):
        raise ValueError("Discount percentage can have at most 2 decimal places.")
    if not ZERO <= tax_percent <= MAX_PERCENT:
        raise ValueError("Tax percentage must be between 0 and 100.")
    if tax_percent != quantize(tax_percent):
        raise ValueError("Tax percentage can have at most 2 decimal places.")
    subtotal = quantize(Decimal(quantity) * rate)
    discount = quantize(subtotal * discount_percent / Decimal("100"))
    taxable = subtotal - discount
    tax = quantize(taxable * tax_percent / Decimal("100"))
    total = quantize(taxable + tax)
    return {"subtotal": subtotal, "discount_amount": discount,
            "tax_amount": tax, "total": total}


def refresh_invoice(invoice: dict[str, Any]) -> dict[str, Any]:
    amounts = calculate_invoice(invoice["quantity"], money(invoice["rate"]),
                                money(invoice.get("discount_percent", ZERO)),
                                money(invoice.get("tax_percent", ZERO)))
    invoice.update(amounts)
    paid = money(invoice.get("amount_paid", ZERO))
    if paid != quantize(paid):
        raise ValueError("Amount paid can have at most 2 decimal places.")
    if paid < ZERO or paid > amounts["total"]:
        raise ValueError("Amount paid must be between 0 and the invoice total.")
    invoice["amount_paid"] = quantize(paid)
    invoice["balance"] = quantize(amounts["total"] - paid)
    invoice["payment_status"] = "Paid" if invoice["balance"] == ZERO else ("Partially Paid" if paid > ZERO else "Unpaid")
    return invoice


def new_invoice(invoice_id: int, customer_name: str, description: str, quantity: int,
                rate: Decimal, *, invoice_date: str | None = None, due_date: str | None = None,
                customer_phone: str = "", customer_email: str = "", customer_address: str = "",
                notes: str = "", discount_percent: Decimal = ZERO,
                tax_percent: Decimal = ZERO, amount_paid: Decimal = ZERO) -> dict[str, Any]:
    if isinstance(invoice_id, bool) or not isinstance(invoice_id, int) or invoice_id <= 0:
        raise ValueError("Invoice ID must be a positive whole number.")
    name, desc = str(customer_name).strip(), str(description).strip()
    if not name:
        raise ValueError("Customer name cannot be empty.")
    if not desc:
        raise ValueError("Description cannot be empty.")
    today = date.today().isoformat()
    inv_date = invoice_date or today
    due = due_date or inv_date
    parse_date(inv_date, "Invoice date")
    parse_date(due, "Due date")
    if due < inv_date:
        raise ValueError("Due date cannot be earlier than invoice date.")
    email = str(customer_email).strip()
    if email and ("@" not in email or email.startswith("@") or email.endswith("@")):
        raise ValueError("Enter a valid customer email address.")
    record = {
        "invoice_id": invoice_id, "customer_name": name, "description": desc,
        "quantity": quantity, "rate": money(rate), "invoice_date": inv_date,
        "due_date": due, "customer_phone": str(customer_phone).strip(),
        "customer_email": email, "customer_address": str(customer_address).strip(),
        "notes": str(notes).strip(), "discount_percent": money(discount_percent),
        "tax_percent": money(tax_percent), "amount_paid": money(amount_paid),
    }
    return refresh_invoice(record)


def validate_invoice(record: Any) -> str | None:
    if not isinstance(record, dict):
        return "Invoice record must be an object."
    missing = REQUIRED_FIELDS - record.keys()
    extra = record.keys() - REQUIRED_FIELDS
    if missing:
        return "Missing fields: " + ", ".join(sorted(missing))
    if extra:
        return "Unexpected fields: " + ", ".join(sorted(extra))
    try:
        if isinstance(record["invoice_id"], bool) or not isinstance(record["invoice_id"], int) or record["invoice_id"] <= 0:
            return "Invoice ID must be a positive integer."
        if isinstance(record["quantity"], bool) or not isinstance(record["quantity"], int):
            return "Quantity must be an integer."
        if not str(record["customer_name"]).strip() or not str(record["description"]).strip():
            return "Customer name and description cannot be empty."
        inv_date = parse_date(record["invoice_date"], "Invoice date")
        due_date = parse_date(record["due_date"], "Due date")
        if due_date < inv_date:
            return "Due date cannot be earlier than invoice date."
        expected = calculate_invoice(record["quantity"], money(record["rate"]),
                                     money(record["discount_percent"]), money(record["tax_percent"]))
        for key in ("subtotal", "discount_amount", "tax_amount", "total"):
            if money(record[key]) != expected[key]:
                return f"Stored {key} does not match the calculated value."
        paid = money(record["amount_paid"])
        balance = money(record["balance"])
        if paid < ZERO or paid > expected["total"] or balance != expected["total"] - paid:
            return "Payment amount or balance is inconsistent."
        expected_status = "Paid" if balance == ZERO else ("Partially Paid" if paid > ZERO else "Unpaid")
        if record["payment_status"] != expected_status:
            return "Payment status is inconsistent."
        for field in ("customer_name", "description", "customer_phone", "customer_email", "customer_address", "notes"):
            if not isinstance(record[field], str):
                return f"{field} must be text."
        email = record["customer_email"].strip()
        if email and ("@" not in email or email.startswith("@") or email.endswith("@")):
            return "Customer email address is invalid."
        return None
    except (ValueError, DecimalException, TypeError, KeyError) as exc:
        return str(exc) or "Invalid invoice data."


def invoice_to_json(record: dict[str, Any]) -> dict[str, Any]:
    result = dict(record)
    for key in MONEY_KEYS:
        result[key] = money_text(money(record[key]))
    result["discount_percent"] = money_text(money(record["discount_percent"]))
    result["tax_percent"] = money_text(money(record["tax_percent"]))
    return result


class InvoiceStore:
    """JSON storage with strict validation, unique backups and atomic writes."""
    def __init__(self, data_file: str | Path = "invoices.json", backup_dir: str | Path = "backups"):
        self.data_file = Path(data_file)
        self.backup_dir = Path(backup_dir)

    def backup(self, label: str = "corrupt") -> Path | None:
        if not self.data_file.exists():
            return None
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        for counter in range(10000):
            suffix = "" if counter == 0 else f"-{counter}"
            destination = self.backup_dir / f"invoices-{label}-{stamp}{suffix}.json.bak"
            try:
                with self.data_file.open("rb") as src, destination.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                shutil.copystat(self.data_file, destination)
                return destination
            except FileExistsError:
                continue
            except OSError:
                try:
                    destination.unlink(missing_ok=True)
                except OSError:
                    pass
                return None
        return None

    def list_backups(self) -> list[Path]:
        if not self.backup_dir.exists():
            return []
        return sorted(self.backup_dir.glob("*.json.bak"), key=lambda item: item.stat().st_mtime, reverse=True)

    def restore_backup(self, backup_path: str | Path) -> list[dict[str, Any]]:
        candidate = Path(backup_path).resolve()
        allowed = self.backup_dir.resolve()
        if candidate.parent != allowed or not candidate.is_file():
            raise ValueError("Choose a backup file from the application's backups folder.")
        restored = InvoiceStore(candidate, self.backup_dir).load()
        if self.data_file.exists() and self.backup("before-restore") is None:
            raise OSError("Could not back up the current invoice file; restore was cancelled.")
        self.save(restored)
        return restored

    def load(self) -> list[dict[str, Any]]:
        if not self.data_file.exists():
            return []
        try:
            with self.data_file.open("r", encoding="utf-8") as handle:
                data = json.load(handle, parse_float=Decimal, parse_int=int)
        except (json.JSONDecodeError, UnicodeDecodeError, RecursionError, ValueError, OSError, DecimalException) as exc:
            self.backup()
            raise ValueError(f"Cannot safely load invoice data: {exc}. Original file was preserved; a backup was attempted.") from None
        if not isinstance(data, list):
            self.backup()
            raise ValueError("Invoice data must be a JSON list. Original file was preserved; a backup was attempted.")
        legacy_fields = {"invoice_id", "customer_name", "description", "quantity", "rate", "total"}
        migrated = []
        for record in data:
            if isinstance(record, dict) and set(record) == legacy_fields:
                try:
                    legacy_rate = money(record["rate"])
                    legacy = new_invoice(record["invoice_id"], record["customer_name"],
                                         record["description"], record["quantity"], legacy_rate)
                    old_total = money(record["total"])
                    if abs(old_total - legacy["total"]) >= CENT:
                        raise ValueError("Legacy total does not match quantity multiplied by rate.")
                    migrated.append(legacy)
                except (ValueError, DecimalException, TypeError) as exc:
                    migrated.append({"__migration_error__": str(exc)})
            else:
                migrated.append(record)
        data = migrated
        issues = []
        seen = set()
        for index, record in enumerate(data, 1):
            problem = validate_invoice(record)
            if problem:
                issues.append(f"Record {index}: {problem}")
            elif record["invoice_id"] in seen:
                issues.append(f"Record {index}: duplicate invoice ID {record['invoice_id']}")
            else:
                seen.add(record["invoice_id"])
        if issues:
            self.backup()
            raise ValueError("Invalid invoice data: " + " | ".join(issues[:10]))
        normalized = []
        for record in data:
            clean = dict(record)
            for key in MONEY_KEYS + ("discount_percent", "tax_percent"):
                clean[key] = money(clean[key])
            normalized.append(clean)
        return normalized

    def save(self, records: list[dict[str, Any]]) -> None:
        for index, record in enumerate(records, 1):
            problem = validate_invoice(record)
            if problem:
                raise ValueError(f"Refusing to save invalid invoice #{index}: {problem}")
        ids = [item["invoice_id"] for item in records]
        if len(ids) != len(set(ids)):
            raise ValueError("Refusing to save duplicate invoice IDs.")
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        temp_path: Path | None = None
        try:
            fd, temp_name = tempfile.mkstemp(prefix="invoices-", suffix=".tmp", dir=self.data_file.parent)
            temp_path = Path(temp_name)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump([invoice_to_json(item) for item in records], handle, indent=4, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.data_file)
            temp_path = None
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass
