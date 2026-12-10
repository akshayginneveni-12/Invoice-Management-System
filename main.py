from invoice_app.cli import InvoiceApp

if __name__ == "__main__":
    try:
        InvoiceApp().run()
    except ValueError as error:
        print(f"The invoice data could not be loaded safely: {error}")
        print("Fix or restore the data file before restarting. No existing data was overwritten.")
