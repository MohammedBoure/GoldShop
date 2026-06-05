from __future__ import annotations

from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
from PySide6.QtGui import QTextDocument

from config import load_settings
from ui.widgets import format_money


def available_printers() -> list[str]:
    return [p.printerName() for p in QPrinterInfo.availablePrinters()]


def print_sale_receipt(sale: dict, items: list[dict]) -> None:
    if not sale:
        raise ValueError("???????? ??? ??????")
    settings = load_settings()
    printer_name = settings.get("printerName") or ""
    printer_info = None
    for p in QPrinterInfo.availablePrinters():
        if p.printerName() == printer_name:
            printer_info = p
            break
    if printer_info is None:
        printers = available_printers()
        if not printers:
            raise RuntimeError("?? ???? ?????? ?????")
        printer_info = QPrinterInfo.defaultPrinter()
    printer = QPrinter(printer_info)
    doc = QTextDocument()
    doc.setHtml(_receipt_html(sale, items, settings))
    doc.print_(printer)


def _receipt_html(sale: dict, items: list[dict], settings: dict) -> str:
    rows = "".join(
        f"<tr><td>{it.get('product_name','')}</td><td>{it.get('quantity')}</td><td>{format_money(it.get('unit_price'))}</td><td>{format_money(it.get('total_price'))}</td></tr>"
        for it in items
    )
    return f"""
    <html dir='rtl'><head><meta charset='utf-8'>
    <style>body{{font-family:Tahoma; font-size:10pt}} table{{width:100%; border-collapse:collapse}} td,th{{border-bottom:1px solid #ddd; padding:4px}}</style>
    </head><body>
    <h2 align='center'>{settings.get('companyName')}</h2>
    <p align='center'>{settings.get('companyAddress')}<br>{settings.get('companyPhone')}</p>
    <hr><p>??? ???????: {sale.get('sale_id')}<br>???????: {sale.get('date')}<br>??????: {sale.get('client_name') or '??? ????'}</p>
    <table><tr><th>??????</th><th>??????</th><th>?????</th><th>????????</th></tr>{rows}</table>
    <h3>????????: {format_money(sale.get('total'))}</h3>
    <p>???????: {format_money(sale.get('paid'))}<br>???????: {format_money(sale.get('remaining'))}</p>
    <p align='center'>????? ???????? ????</p>
    </body></html>
    """
