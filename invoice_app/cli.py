"""Interactive command-line interface."""
from __future__ import annotations
from datetime import date
from decimal import Decimal
from pathlib import Path
from .core import InvoiceStore, new_invoice, money, money_text, refresh_invoice, parse_date
from .exporters import export_csv, export_excel, export_pdf


class InvoiceApp:
    def __init__(self, store: InvoiceStore | None = None):
        self.store = store or InvoiceStore()
        self.invoices = self.store.load()
        self.company = self._load_company()

    def _load_company(self):
        import json
        path = Path("company.json")
        if path.exists():
            try: return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError): return {}
        return {}

    @staticmethod
    def ask(prompt: str, default: str | None = None) -> str:
        value = input(f"{prompt}{f' [{default}]' if default is not None else ''}: ").strip()
        return value if value else (default if default is not None else "")

    @staticmethod
    def ask_int(prompt: str, minimum: int = 1, maximum: int | None = None) -> int:
        while True:
            try:
                value = int(input(f"{prompt}: ").strip())
                if value < minimum or (maximum is not None and value > maximum): raise ValueError
                return value
            except ValueError:
                limit = f" and at most {maximum}" if maximum else ""
                print(f"Enter a whole number between {minimum}{limit}.")

    @staticmethod
    def ask_money(prompt: str, default: str | None = None) -> Decimal:
        while True:
            try:
                raw = input(f"{prompt}{f' [{default}]' if default is not None else ''}: ").strip()
                return money(raw if raw else (default if default is not None else ""))
            except ValueError as error: print(error)

    def commit(self, candidate: list[dict]) -> bool:
        try: self.store.save(candidate)
        except (OSError, ValueError, TypeError) as error:
            print(f"Could not save changes: {error}. Existing data was preserved.")
            return False
        self.invoices[:] = candidate
        return True

    def ask_new_invoice_id(self) -> int:
        while True:
            raw = input("Invoice ID (leave blank for automatic numbering): ").strip()
            if not raw:
                return max((item["invoice_id"] for item in self.invoices), default=0) + 1
            try:
                value = int(raw)
                if value > 0: return value
            except ValueError:
                pass
            print("Enter a positive whole number, or leave it blank for automatic numbering.")

    def add(self):
        invoice_id = self.ask_new_invoice_id()
        if any(x["invoice_id"] == invoice_id for x in self.invoices):
            print("That invoice ID already exists."); return
        name = self.ask("Customer name")
        desc = self.ask("Description")
        quantity = self.ask_int("Quantity", 1, 1_000_000)
        rate = self.ask_money("Rate")
        inv_date = self.ask("Invoice date YYYY-MM-DD", date.today().isoformat())
        due_date = self.ask("Due date YYYY-MM-DD", inv_date)
        phone = self.ask("Customer phone (optional)")
        email = self.ask("Customer email (optional)")
        address = self.ask("Customer address (optional)")
        discount = self.ask_money("Discount percentage", "0")
        tax = self.ask_money("Tax percentage", "0")
        notes = self.ask("Notes (optional)")
        try: record = new_invoice(invoice_id, name, desc, quantity, rate, invoice_date=inv_date,
                                  due_date=due_date, customer_phone=phone, customer_email=email,
                                  customer_address=address, discount_percent=discount,
                                  tax_percent=tax, notes=notes)
        except ValueError as error: print(f"Invoice not created: {error}"); return
        if self.commit(self.invoices + [record]): print("Invoice created and saved.")

    def show(self, records=None):
        records = self.invoices if records is None else records
        if not records: print("No invoices found."); return
        for x in records:
            print("-" * 64)
            print(f"ID: {x['invoice_id']} | Customer: {x['customer_name']} | Status: {x['payment_status']}")
            print(f"Description: {x['description']} | Quantity: {x['quantity']} | Rate: {money_text(x['rate'])}")
            print(f"Date: {x['invoice_date']} | Due: {x['due_date']}")
            print(f"Subtotal: {money_text(x['subtotal'])} | Discount: {money_text(x['discount_amount'])} | Tax: {money_text(x['tax_amount'])}")
            print(f"Total: {money_text(x['total'])} | Paid: {money_text(x['amount_paid'])} | Balance: {money_text(x['balance'])}")
            if x["customer_email"] or x["customer_phone"]: print(f"Contact: {x['customer_phone']} {x['customer_email']}")
            if x["customer_address"]: print(f"Address: {x['customer_address']}")
            if x["notes"]: print(f"Notes: {x['notes']}")
        print("-" * 64)

    def find(self, invoice_id: int):
        return next((x for x in self.invoices if x["invoice_id"] == invoice_id), None)

    def search(self):
        term = self.ask("Search invoice ID, customer, description, phone or email").casefold()
        if not term:
            print("Search text cannot be empty."); return
        results = [x for x in self.invoices if any(term in str(x[key]).casefold() for key in
                   ("invoice_id", "customer_name", "description", "customer_phone", "customer_email"))]
        self.show(results)

    def filter_sort(self):
        print("1 Filter by payment status | 2 Filter by invoice date | 3 Sort by date | 4 Sort by total | 5 Back")
        choice = self.ask("Choice")
        if choice == "1":
            status = self.ask("Status (Paid / Partially Paid / Unpaid)")
            self.show([x for x in self.invoices if x["payment_status"].casefold() == status.casefold()])
        elif choice == "2":
            start = self.ask("Start date YYYY-MM-DD")
            end = self.ask("End date YYYY-MM-DD")
            try:
                parse_date(start, "Start date"); parse_date(end, "End date")
                if end < start: raise ValueError("End date cannot be earlier than start date.")
                self.show([x for x in self.invoices if start <= x["invoice_date"] <= end])
            except ValueError as error: print(error)
        elif choice == "3":
            self.show(sorted(self.invoices, key=lambda x: x["invoice_date"]))
        elif choice == "4":
            self.show(sorted(self.invoices, key=lambda x: x["total"], reverse=True))

    def delete(self):
        invoice_id = self.ask_int("Invoice ID to delete")
        record = self.find(invoice_id)
        if not record: print("Invoice not found."); return
        if self.ask(f"Delete invoice {invoice_id}? Type YES to confirm") != "YES": print("Deletion cancelled."); return
        candidate = [x for x in self.invoices if x["invoice_id"] != invoice_id]
        if self.commit(candidate): print("Invoice deleted.")

    def update(self):
        invoice_id = self.ask_int("Invoice ID to update")
        record = self.find(invoice_id)
        if not record: print("Invoice not found."); return
        self.show([record])
        fields = {"1": "invoice_id", "2": "customer_name", "3": "description", "4": "quantity", "5": "rate",
                  "6": "discount_percent", "7": "tax_percent", "8": "invoice_date", "9": "due_date",
                  "10": "customer_phone", "11": "customer_email", "12": "customer_address", "13": "notes"}
        print("1 ID | 2 Name | 3 Description | 4 Quantity | 5 Rate | 6 Discount % | 7 Tax % | 8 Invoice date | 9 Due date | 10 Phone | 11 Email | 12 Address | 13 Notes | 14 Back")
        choice = self.ask("Field number")
        if choice == "14": return
        if choice not in fields: print("Invalid field."); return
        field = fields[choice]
        updated = dict(record)
        if field == "invoice_id":
            updated[field] = self.ask_int("New invoice ID")
            if any(x["invoice_id"] == updated[field] and x["invoice_id"] != invoice_id for x in self.invoices):
                print("That invoice ID already exists."); return
        elif field == "quantity": updated[field] = self.ask_int("New quantity", 1, 1_000_000)
        elif field in ("rate", "discount_percent", "tax_percent"): updated[field] = self.ask_money("New " + field)
        elif field in ("due_date", "invoice_date"): updated[field] = self.ask("New " + field + " YYYY-MM-DD")
        else: updated[field] = self.ask("New " + field)
        try:
            if field in ("quantity", "rate", "discount_percent", "tax_percent"):
                refresh_invoice(updated)
            from .core import validate_invoice
            issue = validate_invoice(updated)
            if issue: raise ValueError(issue)
        except ValueError as error: print(f"Update rejected: {error}"); return
        candidate = [updated if x["invoice_id"] == invoice_id else x for x in self.invoices]
        if self.commit(candidate): print("Invoice updated.")

    def backup_restore(self):
        print("1 Create backup | 2 Restore backup | 3 Back")
        choice = self.ask("Choice")
        if choice == "1":
            path = self.store.backup("manual")
            print(f"Backup created: {path}" if path else "No saved invoice file exists to back up.")
        elif choice == "2":
            backups = self.store.list_backups()
            if not backups: print("No backups are available."); return
            for index, path in enumerate(backups, 1): print(f"{index}. {path.name}")
            selected = self.ask_int("Backup number", 1, len(backups))
            if self.ask("This replaces the current invoice file. Type RESTORE to confirm") != "RESTORE":
                print("Restore cancelled."); return
            try:
                restored = self.store.restore_backup(backups[selected - 1])
                self.invoices[:] = restored
                print(f"Restored {len(restored)} invoice(s).")
            except (OSError, ValueError) as error: print("Restore failed safely:", error)

    def record_payment(self):
        invoice_id = self.ask_int("Invoice ID")
        record = self.find(invoice_id)
        if not record: print("Invoice not found."); return
        amount = self.ask_money("Payment received")
        if amount <= 0: print("Payment must be greater than zero."); return
        updated = dict(record)
        try:
            updated["amount_paid"] = money(updated["amount_paid"] + amount)
            refresh_invoice(updated)
        except ValueError as error: print(f"Payment rejected: {error}"); return
        candidate = [updated if x["invoice_id"] == invoice_id else x for x in self.invoices]
        if self.commit(candidate): print(f"Payment recorded. Remaining balance: {money_text(updated['balance'])}")

    def reports(self):
        total = sum((x["total"] for x in self.invoices), Decimal("0"))
        paid = sum((x["amount_paid"] for x in self.invoices), Decimal("0"))
        balance = sum((x["balance"] for x in self.invoices), Decimal("0"))
        counts = {status: sum(x["payment_status"] == status for x in self.invoices) for status in ("Paid", "Partially Paid", "Unpaid")}
        print(f"Invoices: {len(self.invoices)} | Total value: {money_text(total)} | Received: {money_text(paid)} | Outstanding: {money_text(balance)}")
        print("Payment status counts:", counts)
        print("Overdue unpaid invoices:")
        overdue = [x for x in self.invoices if x["balance"] > 0 and x["due_date"] < date.today().isoformat()]
        self.show(overdue)

    def exports(self):
        print("1 CSV | 2 Excel | 3 PDF for one invoice | 4 Back")
        choice = self.ask("Export choice")
        try:
            if choice == "1": print("Exported:", export_csv(self.invoices, "exports/invoices.csv"))
            elif choice == "2": print("Exported:", export_excel(self.invoices, "exports/invoices.xlsx"))
            elif choice == "3":
                invoice_id = self.ask_int("Invoice ID")
                record = self.find(invoice_id)
                if not record: print("Invoice not found."); return
                print("Exported:", export_pdf(record, f"exports/invoice-{invoice_id}.pdf", self.company))
        except (OSError, RuntimeError, ValueError) as error: print("Export failed:", error)

    def run(self):
        actions = {"1": self.add, "2": self.show, "3": self.search, "4": self.update,
                   "5": self.delete, "6": self.record_payment, "7": self.reports, "8": self.exports,
                   "9": self.filter_sort, "10": self.backup_restore}
        while True:
            print("\n========== INVOICE MANAGEMENT SYSTEM ==========")
            print("1 Create | 2 View | 3 Search | 4 Update | 5 Delete | 6 Record payment | 7 Reports | 8 Export | 9 Filter/Sort | 10 Backup/Restore | 0 Exit")
            try: choice = input("Choose an option: ").strip()
            except (KeyboardInterrupt, EOFError): print("\nExiting. Previously saved invoices are safe."); return
            if choice == "0": print("Goodbye!"); return
            action = actions.get(choice)
            if action is None: print("Choose a valid option from 0 to 10."); continue
            try: action()
            except (KeyboardInterrupt, EOFError): print("\nOperation interrupted. No incomplete change was saved.")
            except Exception as error: print(f"Operation failed safely: {error}")
