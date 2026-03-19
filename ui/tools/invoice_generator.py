# ui/tools/invoice_generator.py

import os
import json
import re  
from datetime import datetime
from PySide6.QtGui import QTextDocument, QPageSize, QPageLayout, QDesktopServices
from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtPrintSupport import QPrinter

def generate_invoice_pdf(sale_id, client_name, items, total_brut, discount, net, paid, remainder, show_discount=True):
    """
    Generates and opens a PDF invoice for a given sale.
    :param show_discount: Boolean to hide/show the 'Total Brut' and 'Remise' fields.
    """
    # 1. Load shop configurations from config.json
    config = {}
    if os.path.exists("config.json"):
        try:
            with open("config.json", 'r', encoding='utf-8') as f:
                config = json.load(f)
        except Exception as e:
            print(f"Error reading config: {e}")

    shop_name    = config.get("shop_name", "Mon Magasin")
    address      = config.get("shop_address", "")
    phone        = config.get("shop_phone", "")
    rc           = config.get("shop_rc", "")
    nif          = config.get("shop_nif", "")
    header_txt   = config.get("receipt_header", "")
    footer_txt   = config.get("receipt_footer", "")
    currency     = config.get("currency", "DA")
    invoice_dir  = config.get("invoice_path", "./factures")

    # Check if fully paid or installment (Acompte) / Versement
    is_fully_paid = (remainder <= 0.01)
    
    if not items:
        invoice_title = "REÇU DE VERSEMENT"
        file_prefix = "Versement" # 🟢 لتسمية الملف
    else:
        invoice_title = "FACTURE" if is_fully_paid else "VERSEMENT (ACOMPTE)"
        file_prefix = "Facture" if is_fully_paid else "Acompte" # 🟢 لتسمية الملف

    # 2. Build product rows and calculate totals
    items_html = ""
    total_weight = 0.0
    
    for item in items:
        name          = item.get('name', 'Article')
        is_weight     = (item.get('item_type', 'WEIGHT') == 'WEIGHT')
        qty_or_weight = float(item.get('cart_sold_weight', 0)) if is_weight else float(item.get('cart_sold_qty', 0))
        line_total    = float(item.get('cart_line_total', 0))
        unit_label    = "g" if is_weight else "pcs"

        if is_weight:
            total_weight += qty_or_weight

        allocated_payment = float(item.get('allocated_payment', line_total))
        unpaid_amt = line_total - allocated_payment
        
        rem_weight = 0.0
        if is_weight and line_total > 0:
            item_rate = line_total / qty_or_weight
            rem_weight = unpaid_amt / item_rate
            reste_str = f"{rem_weight:.2f} g"
        else:
            reste_str = f"{unpaid_amt:,.0f} {currency}"

        # Build table rows
        items_html += f"""
        <tr>
            <td style="padding:4px 2px; border-bottom:1px solid #dddddd; font-size:10px; color:#333333;">{name}</td>
            <td style="padding:4px 2px; border-bottom:1px solid #dddddd; font-size:10px; color:#333333; text-align:center;">{qty_or_weight:.2f} {unit_label}</td>
            <td style="padding:4px 2px; border-bottom:1px solid #dddddd; font-size:10px; color:#000000; text-align:right; font-weight:bold;">{line_total:,.2f}</td>
        """
        
        if not is_fully_paid:
            items_html += f"""
            <td style="padding:4px 2px; border-bottom:1px solid #dddddd; font-size:10px; color:#27ae60; text-align:right; font-weight:bold;">{allocated_payment:,.2f}</td>
            <td style="padding:4px 2px; border-bottom:1px solid #dddddd; font-size:10px; color:#c0392b; text-align:center; font-weight:bold;">{reste_str}</td>
            """
        items_html += "</tr>"

    # 3. Calculate Equivalent Paid Weight (الوزن المدفوع ثمنه)
    paid_weight_equiv = 0.0
    if net > 0 and total_weight > 0:
        paid_weight_equiv = (paid / net) * total_weight

    # Calculate total remaining weight (for the Reste summary)
    remainder_weight = 0.0
    price_base = net if net > 0 else total_brut
    
    if remainder > 0 and price_base > 0 and total_weight > 0:
        avg_price_per_gram = price_base / total_weight
        remainder_weight = remainder / avg_price_per_gram

    if total_weight > 0:
        reste_text = f"{remainder_weight:,.2f} g"
    else:
        reste_text = f"{remainder:,.2f} {currency}"

    # Table headers logic
    table_headers = f"""
        <th style="padding: 4px 2px; background-color: #f5f5f5; border-top: 2px solid #333333; border-bottom: 2px solid #333333; text-align: left; font-size: 10px; color: #333333; text-transform: uppercase;">Désignation</th>
        <th style="padding: 4px 2px; background-color: #f5f5f5; border-top: 2px solid #333333; border-bottom: 2px solid #333333; text-align: center; font-size: 10px; color: #333333; text-transform: uppercase;">Qté/Pds</th>
        <th style="padding: 4px 2px; background-color: #f5f5f5; border-top: 2px solid #333333; border-bottom: 2px solid #333333; text-align: right; font-size: 10px; color: #333333; text-transform: uppercase;">Total</th>
    """
    if not is_fully_paid:
        table_headers += f"""
        <th style="padding: 4px 2px; background-color: #e8f8f5; border-top: 2px solid #333333; border-bottom: 2px solid #333333; text-align: right; font-size: 10px; color: #27ae60; text-transform: uppercase;">Payé</th>
        <th style="padding: 4px 2px; background-color: #fdedec; border-top: 2px solid #333333; border-bottom: 2px solid #333333; text-align: center; font-size: 10px; color: #c0392b; text-transform: uppercase;">Reste</th>
        """

    # Payment summary block (Conditional Discount)
    payment_summary_html = ""
    
    if show_discount:
        payment_summary_html += f"""
        <tr>
            <td style="padding: 4px; text-align: right; color: #555555;">Total Brut :</td>
            <td style="padding: 4px; text-align: right; color: #000000; width: 100px;">{total_brut:,.2f}</td>
        </tr>
        <tr>
            <td style="padding: 4px; text-align: right; color: #555555; border-bottom: 1px solid #eeeeee;">Remise :</td>
            <td style="padding: 4px; text-align: right; color: #000000; border-bottom: 1px solid #eeeeee;">{discount:,.2f}</td>
        </tr>
        """
        
    payment_summary_html += f"""
        <tr>
            <td style="padding: 6px 4px; text-align: right; font-size: 12px; font-weight: bold; color: #000000;">NET À PAYER :</td>
            <td style="padding: 6px 4px; text-align: right; font-size: 12px; font-weight: bold; color: #000000; background-color: #f9f9f9; border: 1px solid #dddddd;">{net:,.2f}</td>
        </tr>
    """
    
    if not is_fully_paid:
        payment_summary_html += f"""
        <tr>
            <td style="padding: 4px; text-align: right; color: #555555; margin-top: 5px;">Montant Payé :</td>
            <td style="padding: 4px; text-align: right; color: #27ae60; font-weight: bold;">{paid:,.2f}</td>
        </tr>
        <tr>
            <td style="padding: 4px; text-align: right; color: #c0392b; font-weight: bold;">Reste (Acompte) :</td>
            <td style="padding: 4px; text-align: right; color: #c0392b; font-weight: bold;">{reste_text}</td>
        </tr>
        """

    # Left side summary (Text + Paid Weight Box)
    left_summary_html = """
        <p><i>Arrêté la présente à la somme de :</i><br>
        .......................................................</p>
    """
    
    if total_weight > 0:
        left_summary_html += f"""
        <div style="margin-top: 15px; padding: 8px; background-color: #e8f8f5; border: 1px solid #27ae60; border-radius: 5px; text-align: center; width: 90%;">
            <span style="font-size: 10px; color: #2c3e50; font-weight: bold;">BILAN POIDS (الوزن المدفوع):</span><br>
            <span style="font-size: 12px; color: #27ae60; font-weight: bold;">{paid_weight_equiv:.2f} g <span style="font-size: 10px; color: #666;">sur</span> {total_weight:.2f} g</span>
        </div>
        """

    # Return policy (only if fully paid)
    return_policy_html = ""
    if is_fully_paid:
        return_policy_html = """
        <div style="margin-top: 30px; text-align: center; border-top: 1px dashed #aaaaaa; padding-top: 10px;">
            <p style="margin: 0; font-size: 11px; font-weight: bold; color: #2c3e50;">
                Le produit vendu n'est ni repris ni échangé.<br>
                <span style="font-size: 13px;" dir="rtl">المنتج المباع لا يرد ولا يستبدل. شكراً لتفهمكم.</span>
            </p>
        </div>
        """

    # 4. Build final HTML structure
    html = f"""<!DOCTYPE html>
        <html>
        <head><meta charset="UTF-8"></head>
        <body style="font-family: Arial, sans-serif; margin: 0; padding: 0; background-color: #ffffff;">

        <div style="padding: 0px; margin: 0px;">
            
            <table width="100%" style="border: none; margin-bottom: 15px;">
                <tr>
                    <td width="55%" style="vertical-align: top; padding: 0;">
                        <h1 style="margin: 0; font-size: 20px; color: #000000; text-transform: uppercase; letter-spacing: 1px;">{shop_name}</h1>
                        <div style="margin-top: 5px; font-size: 10px; color: #555555; line-height: 1.4;">
                            {address}<br>
                            <strong>Tél :</strong> {phone}<br>
                            <strong>RC :</strong> {rc} &nbsp;|&nbsp; <strong>NIF :</strong> {nif}
                        </div>
                    </td>
                    <td width="45%" style="vertical-align: top; text-align: right; padding: 0;">
                        <h2 style="margin: 0; font-size: 18px; color: #333333; letter-spacing: 1px;">{invoice_title}</h2>
                        <div style="margin-top: 5px; font-size: 12px; color: #000000;">
                            <strong>N° {sale_id:05d}</strong>
                        </div>
                        <table width="100%" style="margin-top: 10px; font-size: 10px; color: #333333;">
                            <tr>
                                <td style="text-align: right; padding-bottom: 3px;"><strong>Date :</strong></td>
                                <td style="text-align: right; padding-bottom: 3px;">{datetime.now().strftime('%Y-%m-%d')}</td>
                            </tr>
                            <tr>
                                <td style="text-align: right; padding-bottom: 3px;"><strong>Heure :</strong></td>
                                <td style="text-align: right; padding-bottom: 3px;">{datetime.now().strftime('%H:%M')}</td>
                            </tr>
                            <tr>
                                <td style="text-align: right; padding-top: 3px; border-top: 1px solid #eeeeee;"><strong>Client :</strong></td>
                                <td style="text-align: right; padding-top: 3px; border-top: 1px solid #eeeeee;"><strong>{client_name}</strong></td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <table width="100%" style="border-collapse: collapse; margin-bottom: 15px;">
                <thead>
                    <tr>
                        {table_headers}
                    </tr>
                </thead>
                <tbody>
                    {items_html}
                </tbody>
            </table>

            <table width="100%" style="border: none;">
                <tr>
                    <td width="40%" style="vertical-align: bottom; padding-right: 5px; font-size: 9px; color: #777777;">
                        {left_summary_html}
                    </td>
                    <td width="60%" style="vertical-align: top; padding: 0;">
                        <table width="100%" style="border-collapse: collapse; font-size: 11px;">
                            {payment_summary_html}
                        </table>
                    </td>
                </tr>
            </table>

            {return_policy_html}
            
            <div style="margin-top: 10px; text-align: center; font-size: 9px; color: #777777;">
                {footer_txt}
            </div>

        </div>
        </body>
        </html>"""

    # 🟢 5. Save and open the PDF (نظام المجلدات الجديد)
    
    # 5.1 تنظيف اسم الزبون من الرموز الممنوعة في الويندوز
    safe_client_name = re.sub(r'[\\/*?:"<>|]', "", client_name).strip()
    if not safe_client_name:
        safe_client_name = "Client_Inconnu"
        
    # 5.2 إنشاء مجلد خاص بالزبون داخل مجلد الفواتير الرئيسي
    client_dir = os.path.join(invoice_dir, safe_client_name)
    os.makedirs(client_dir, exist_ok=True)

    # 5.3 تسمية الملف بناءً على (التاريخ _ نوع العملية _ رقم العملية)
    date_str = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    pdf_filename = f"{date_str}_{file_prefix}_N{sale_id:05d}.pdf"
    
    pdf_path = os.path.abspath(os.path.join(client_dir, pdf_filename))

    printer = QPrinter()
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(pdf_path)
    printer.setPageSize(QPageSize(QPageSize.A5))
    
    margins = QMarginsF(2, 2, 2, 2)
    printer.setPageMargins(margins, QPageLayout.Millimeter)

    doc = QTextDocument()
    doc.setDocumentMargin(0)
    doc.setHtml(html)
    
    printable_rect = printer.pageLayout().paintRectPixels(printer.resolution())
    doc.setTextWidth(printable_rect.width()) 

    doc.print_(printer)
    QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))