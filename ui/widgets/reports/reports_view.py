# ui/widgets/reports/reports_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, 
    QPushButton, QFrame, QGridLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QGroupBox, QDialog, QDateEdit, QFileDialog, QMessageBox
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QFont, QColor, QTextDocument
from PySide6.QtPrintSupport import QPrinter
import qtawesome as qta
import datetime
import calendar
from ui.deferred_loading import defer_initial_load
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)

# ============================================================
# 1. Dialog: Détails des Artisans
# ============================================================
class ArtisanStatsDialog(QDialog):
    def __init__(self, artisan_data, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Statistiques par Artisan")
        self.setFixedWidth(500)
        self.setMinimumHeight(300)
        
        layout = QVBoxLayout(self)
        
        lbl_title = QLabel("Détails des paiements aux artisans (Pièces livrées)")
        lbl_title.setStyleSheet("font-weight: bold; font-size: 14px; color: #2c3e50; margin-bottom: 10px;")
        lbl_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_title)
        
        table = QTableWidget()
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(["Nom de l'Artisan", "Nombre de Pièces", "Total Payé (DA)"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        apply_touch_table_defaults(table)
        
        table.setRowCount(len(artisan_data))
        for row, data in enumerate(artisan_data):
            table.setItem(row, 0, QTableWidgetItem(data.get('artisan_name', 'Inconnu')))
            
            count_val = data.get('repairs_count') or data.get('items_count') or 0
            count_item = QTableWidgetItem(str(count_val))
            count_item.setTextAlignment(Qt.AlignCenter)
            table.setItem(row, 1, count_item)
            
            money_item = QTableWidgetItem(f"{float(data.get('total_paid', 0)):,.2f}")
            money_item.setTextAlignment(Qt.AlignCenter)
            money_item.setForeground(QColor("#c0392b"))
            table.setItem(row, 2, money_item)
            
        layout.addWidget(table)
        
        btn_close = QPushButton("Fermer")
        btn_close.clicked.connect(self.accept)
        apply_touch_button_defaults(btn_close)
        layout.addWidget(btn_close)

# ============================================================
# 2. StatBox Widget
# ============================================================
class StatBox(QFrame):
    def __init__(self, title, default_color, parent=None):
        super().__init__(parent)
        self.default_color = default_color
        self.setStyleSheet(f"""
            QFrame {{
                background-color: white;
                border-radius: 8px;
                border-left: 5px solid {default_color};
                border: 1px solid #ddd;
            }}
        """)
        layout = QVBoxLayout(self)
        
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("color: #7f8c8d; font-size: 13px; font-weight: bold; border: none;")
        
        self.lbl_value = QLabel("0.00 DA")
        self.lbl_value.setStyleSheet(f"color: {default_color}; font-size: 22px; font-weight: bold; border: none;")
        
        layout.addWidget(lbl_title)
        layout.addWidget(self.lbl_value)

    def set_value(self, val_float, is_main=False):
        self.lbl_value.setText(f"{val_float:,.2f} DA")
        
        font_size = "26px" if is_main else "22px"
        font_weight = "900" if is_main else "bold"
        border_left = "10px" if is_main else "5px"

        if val_float < 0:
            color = "#c0392b"
            bg = "#ffebee" if is_main else "#ffffff"
        else:
            color = self.default_color
            bg = "#ffffff"

        self.lbl_value.setStyleSheet(f"color: {color}; font-size: {font_size}; font-weight: {font_weight}; border: none;")
        self.setStyleSheet(f"QFrame {{ background-color: {bg}; border-radius: 8px; border-left: {border_left} solid {color}; border: 1px solid #ddd; }}")

# ============================================================
# 3. ReportsView Main Widget
# ============================================================
class ReportsView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.artisan_breakdown_data = [] 
        self.current_report = None
        self.current_report_dates = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # ==========================================
        # 1. En-tête et Filtres (النطاق التاريخي)
        # ==========================================
        header_layout = QHBoxLayout()
        
        lbl_title = QLabel("📊 Rapport Financier Périodique")
        lbl_title.setStyleSheet("font-size: 22px; font-weight: bold; color: #2c3e50;")
        
        current_date = datetime.datetime.now()
        
        self.date_start = QDateEdit()
        self.date_start.setCalendarPopup(True)
        self.date_start.setDisplayFormat("yyyy-MM-dd")
        self.date_start.setDate(QDate(current_date.year, current_date.month, 1))
        self.date_start.setStyleSheet("font-size: 14px; padding: 5px; min-width: 120px;")
        apply_touch_input_defaults(self.date_start)

        self.date_end = QDateEdit()
        self.date_end.setCalendarPopup(True)
        self.date_end.setDisplayFormat("yyyy-MM-dd")
        self.date_end.setDate(QDate(current_date.year, current_date.month, current_date.day))
        self.date_end.setStyleSheet("font-size: 14px; padding: 5px; min-width: 120px;")
        apply_touch_input_defaults(self.date_end)

        self.btn_generate = QPushButton(" Générer le Rapport")
        self.btn_generate.setIcon(qta.icon("fa5s.chart-line", color="white"))
        self.btn_generate.setStyleSheet("""
            QPushButton { background-color: #2980b9; color: white; font-weight: bold; padding: 8px 15px; border-radius: 5px; font-size: 14px; }
            QPushButton:hover { background-color: #3498db; }
        """)
        self.btn_generate.clicked.connect(self.generate_report)
        apply_touch_button_defaults(self.btn_generate, primary=True)

        self.btn_print = QPushButton(" Imprimer")
        self.btn_print.setIcon(qta.icon("fa5s.print", color="white"))
        self.btn_print.clicked.connect(self.print_report)
        self.btn_export_xlsx = QPushButton(" Exporter XLSX")
        self.btn_export_xlsx.setIcon(qta.icon("fa5s.file-excel", color="white"))
        self.btn_export_xlsx.setProperty("permission_key", "reports_export")
        self.btn_export_xlsx.clicked.connect(self.export_report_xlsx)
        self.btn_export_pdf = QPushButton(" Exporter PDF")
        self.btn_export_pdf.setIcon(qta.icon("fa5s.file-pdf", color="white"))
        self.btn_export_pdf.setProperty("permission_key", "reports_export")
        self.btn_export_pdf.clicked.connect(self.export_report_pdf)
        for button in (self.btn_print, self.btn_export_xlsx, self.btn_export_pdf):
            button.setStyleSheet(
                "background-color: #34495e; color: white; font-weight: bold; "
                "padding: 8px 15px; border-radius: 5px; font-size: 14px;"
            )
            apply_touch_button_defaults(button)

        header_layout.addWidget(lbl_title)
        header_layout.addStretch()
        header_layout.addWidget(QLabel("<b>Du :</b>"))
        header_layout.addWidget(self.date_start)
        header_layout.addWidget(QLabel("<b>Au :</b>"))
        header_layout.addWidget(self.date_end)
        header_layout.addWidget(self.btn_generate)
        header_layout.addWidget(self.btn_print)
        header_layout.addWidget(self.btn_export_xlsx)
        header_layout.addWidget(self.btn_export_pdf)
        
        layout.addLayout(header_layout)

        catalog = QGroupBox("Catalogue des rapports")
        catalog_layout = QHBoxLayout(catalog)
        self.btn_financial_card = QPushButton("Rapport financier periodique\nVentes, reparations, depenses")
        self.btn_financial_card.clicked.connect(self.generate_report)
        apply_touch_button_defaults(self.btn_financial_card, primary=True)
        catalog_layout.addWidget(self.btn_financial_card)
        catalog_layout.addWidget(QLabel("Choisissez la periode puis actualisez, imprimez ou exportez."))
        layout.addWidget(catalog)

        # ==========================================
        # 2. Section: Ventes
        # ==========================================
        group_sales = QGroupBox("💰 Statistiques des Ventes")
        group_sales.setStyleSheet("QGroupBox { font-weight: bold; color: #2980b9; font-size: 14px; }")
        grid_sales = QGridLayout(group_sales)
        
        self.box_sales = StatBox("Chiffre d'Affaires (Total Ventes)", "#2980b9")
        self.box_cogs = StatBox("Coût d'Achat (Or Brut + Façon)", "#e67e22") 
        self.box_margin = StatBox("Bénéfice Net (Marge Seule)", "#8e44ad")  
        
        grid_sales.addWidget(self.box_sales, 0, 0)
        grid_sales.addWidget(self.box_cogs, 0, 1)
        grid_sales.addWidget(self.box_margin, 0, 2)
        layout.addWidget(group_sales)

        # ==========================================
        # 3. Section: Réparations
        # ==========================================
        group_repairs = QGroupBox("🛠️ Statistiques des Réparations")
        group_repairs.setStyleSheet("QGroupBox { font-weight: bold; color: #d35400; font-size: 14px; }")
        grid_repairs = QGridLayout(group_repairs)
        
        self.box_rep_revenue = StatBox("Entrées Clients", "#3498db")
        self.box_rep_cost = StatBox("Coûts Artisans", "#e74c3c")
        self.box_rep_profit = StatBox("Bénéfice Réparations", "#2ecc71")
        
        self.btn_artisan_details = QPushButton(" Détails Artisans")
        self.btn_artisan_details.setIcon(qta.icon("fa5s.users-cog", color="white"))
        self.btn_artisan_details.setStyleSheet("background-color: #f39c12; color: white; font-weight: bold; padding: 10px; border-radius: 5px; height: 40px;")
        self.btn_artisan_details.clicked.connect(self.show_artisan_stats)
        apply_touch_button_defaults(self.btn_artisan_details)
        
        grid_repairs.addWidget(self.box_rep_revenue, 0, 0)
        grid_repairs.addWidget(self.box_rep_cost, 0, 1)
        grid_repairs.addWidget(self.box_rep_profit, 0, 2)
        grid_repairs.addWidget(self.btn_artisan_details, 0, 3)
        layout.addWidget(group_repairs)

        # ==========================================
        # 4. Section: Bilan Global & Dépenses
        # ==========================================
        group_global = QGroupBox("📈 Bilan Global & Dépenses")
        group_global.setStyleSheet("QGroupBox { font-weight: bold; color: #27ae60; font-size: 14px; }")
        grid_global = QGridLayout(group_global)
        
        self.box_expenses = StatBox("Dépenses (Charges)", "#c0392b")
        self.box_net = StatBox("BÉNÉFICE NET GLOBAL", "#27ae60")
        
        grid_global.addWidget(self.box_expenses, 0, 0)
        grid_global.addWidget(self.box_net, 0, 1)
        layout.addWidget(group_global)

        # ==========================================
        # 5. Tableau Détails des Dépenses (4 أعمدة)
        # ==========================================
        lbl_table = QLabel("Détail des Dépenses (Par Devise et Catégorie):")
        lbl_table.setStyleSheet("font-weight: bold; color: #7f8c8d; margin-top: 10px;")
        layout.addWidget(lbl_table)
        
        self.table = QTableWidget()
        self.table.setColumnCount(4) 
        self.table.setHorizontalHeaderLabels(["Catégorie Dépense", "Montant Original", "Devise", "Équivalent (DA)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        apply_touch_table_defaults(self.table)
        self.table.setStyleSheet("""
            QTableWidget { background-color: white; border: 1px solid #ced4da; border-radius: 5px; font-size: 14px;}
            QHeaderView::section { background-color: #f1f3f5; font-weight: bold; padding: 8px; border: none; border-bottom: 2px solid #dee2e6;}
        """)
        layout.addWidget(self.table)

        defer_initial_load(self, self.refresh_data)

    def generate_report(self):
        # استخراج التاريخ من أدوات التحديد
        start_date = self.date_start.date().toString("yyyy-MM-dd")
        end_date = self.date_end.date().toString("yyyy-MM-dd")
        
        try:
            # 1. جلب المصاريف عبر الدالة المخصصة للنطاق التاريخي
            report = self.manager.reports.get_custom_range_summary(start_date, end_date)
            self.current_report = report
            self.current_report_dates = (start_date, end_date)
            expenses = float(report.get('expenses_total') or 0.0)
            
            sales_total = float(report.get('sales_total', 0.0))
            cogs_total = float(report.get('cogs_total', 0.0))
            sales_margin = sales_total - cogs_total

            self.box_sales.set_value(sales_total)
            self.box_cogs.set_value(cogs_total)
            self.box_margin.set_value(sales_margin)
            self.box_expenses.set_value(expenses)

            # 3. إحصائيات الإصلاحات بالنطاق التاريخي
            repair_stats = {'total_revenue': 0, 'total_cost': 0, 'net_profit': 0, 'artisan_breakdown': []}
            if hasattr(self.manager, 'repairs') and hasattr(self.manager.repairs, 'get_repair_statistics'):
                repair_stats = self.manager.repairs.get_repair_statistics(start_date, end_date)
                
            rep_rev = float(repair_stats.get('total_revenue') or 0.0)
            rep_cost = float(repair_stats.get('total_cost') or 0.0)
            rep_profit = rep_rev - rep_cost
                
            self.box_rep_revenue.set_value(rep_rev)
            self.box_rep_cost.set_value(rep_cost)
            self.box_rep_profit.set_value(rep_profit)
            
            self.artisan_breakdown_data = report.get('artisan_breakdown') or repair_stats.get('artisan_breakdown', [])

            # 4. الحساب النهائي الشامل
            global_net = sales_margin + rep_profit - expenses
            self.box_net.set_value(global_net, is_main=True)

            # 5. ملء جدول المصاريف بالتفاصيل المعالجة بالوقت
            breakdown = report.get('expenses_breakdown', [])
            if not breakdown:
                self.table.setRowCount(1)
                self.table.clearSpans()
                self.table.setSpan(0, 0, 1, self.table.columnCount())
                empty_item = QTableWidgetItem("Aucune depense trouvee pour cette periode.")
                empty_item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(0, 0, empty_item)
                return
            self.table.clearSpans()
            self.table.setRowCount(len(breakdown))
            for row_idx, row_data in enumerate(breakdown):
                
                cat_item = QTableWidgetItem(str(row_data.get('category', '')))
                cat_item.setTextAlignment(Qt.AlignCenter)
                
                orig_val = float(row_data.get('original_amount', 0))
                if row_data.get('currency_code') in ['OR', 'ARG']:
                    orig_item = QTableWidgetItem(f"{orig_val:,.3f}")
                else:
                    orig_item = QTableWidgetItem(f"{orig_val:,.2f}")
                orig_item.setTextAlignment(Qt.AlignCenter)
                
                curr_item = QTableWidgetItem(str(row_data.get('currency_code', 'DZD')))
                curr_item.setTextAlignment(Qt.AlignCenter)
                
                dzd_val = float(row_data.get('amount_dzd', 0))
                amount_item = QTableWidgetItem(f"{dzd_val:,.2f} DA")
                amount_item.setTextAlignment(Qt.AlignCenter)
                amount_item.setForeground(QColor("#c0392b"))
                amount_item.setFont(QFont("", -1, QFont.Bold))
                
                self.table.setItem(row_idx, 0, cat_item)
                self.table.setItem(row_idx, 1, orig_item)
                self.table.setItem(row_idx, 2, curr_item)
                self.table.setItem(row_idx, 3, amount_item)
            
        except Exception as e:
            import logging
            logging.error(f"Erreur génération rapport: {e}")
            self._show_action_error(
                "Rapport impossible",
                "Impossible de generer le rapport. Verifiez la periode puis touchez Generer le Rapport pour reessayer.",
                e,
            )

    def _show_action_error(self, title, message, error):
        QMessageBox.warning(
            self,
            title,
            f"{message}\n\nDetail technique: {error}",
        )

    def _ensure_current_report(self):
        if not self.current_report:
            self.generate_report()
        return bool(self.current_report)

    def _report_rows(self):
        report = self.current_report or {}
        return report.get("expenses_breakdown") or []

    def _report_html(self):
        start_date, end_date = self.current_report_dates or ("-", "-")
        rows = self._report_rows()
        body = "".join(
            "<tr>"
            f"<td>{row.get('category', '')}</td>"
            f"<td>{float(row.get('original_amount', 0)):,.3f}</td>"
            f"<td>{row.get('currency_code', 'DZD')}</td>"
            f"<td>{float(row.get('amount_dzd', 0)):,.2f} DA</td>"
            "</tr>"
            for row in rows
        ) or "<tr><td colspan='4'>Aucune depense trouvee pour cette periode.</td></tr>"
        return f"""
        <h1>Rapport financier periodique</h1>
        <p>Periode: {start_date} au {end_date}</p>
        <p>Ventes: {float((self.current_report or {}).get('sales_total') or 0):,.2f} DA</p>
        <p>Depenses: {float((self.current_report or {}).get('expenses_total') or 0):,.2f} DA</p>
        <table border="1" cellspacing="0" cellpadding="5">
            <tr><th>Categorie</th><th>Montant original</th><th>Devise</th><th>Equivalent DA</th></tr>
            {body}
        </table>
        """

    def export_report_xlsx(self):
        if not self._ensure_current_report():
            return
        start_date, end_date = self.current_report_dates or ("rapport", "rapport")
        default_name = f"Rapport_Financier_{start_date}_{end_date}.xlsx"
        path, _selected = QFileDialog.getSaveFileName(
            self, "Exporter le rapport financier", default_name, "Excel Workbook (*.xlsx)"
        )
        if not path:
            return
        try:
            from openpyxl import Workbook

            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "Rapport"
            sheet.append(["Periode", start_date, end_date])
            sheet.append(["Ventes", float(self.current_report.get("sales_total") or 0)])
            sheet.append(["Couts", float(self.current_report.get("cogs_total") or 0)])
            sheet.append(["Depenses", float(self.current_report.get("expenses_total") or 0)])
            sheet.append([])
            sheet.append(["Categorie", "Montant original", "Devise", "Equivalent DA"])
            for row in self._report_rows():
                sheet.append([
                    row.get("category", ""),
                    float(row.get("original_amount", 0)),
                    row.get("currency_code", "DZD"),
                    float(row.get("amount_dzd", 0)),
                ])
            workbook.save(path)
        except Exception as exc:
            self._show_action_error(
                "Export XLSX impossible",
                "Le fichier XLSX n'a pas ete cree. Verifiez le chemin puis reessayez l'export.",
                exc,
            )
            return
        QMessageBox.information(self, "Export", "Rapport XLSX exporte.")

    def export_report_pdf(self):
        if not self._ensure_current_report():
            return
        start_date, end_date = self.current_report_dates or ("rapport", "rapport")
        default_name = f"Rapport_Financier_{start_date}_{end_date}.pdf"
        path, _selected = QFileDialog.getSaveFileName(
            self, "Exporter le rapport financier", default_name, "PDF (*.pdf)"
        )
        if not path:
            return
        try:
            printer = QPrinter(QPrinter.PrinterResolution)
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(path)
            document = QTextDocument()
            document.setHtml(self._report_html())
            document.print_(printer)
        except Exception as exc:
            self._show_action_error(
                "Export PDF impossible",
                "Le fichier PDF n'a pas ete cree. Verifiez le chemin puis reessayez l'export.",
                exc,
            )
            return
        QMessageBox.information(self, "Export", "Rapport PDF exporte.")

    def _send_to_printer(self):
        printer = QPrinter(QPrinter.PrinterResolution)
        document = QTextDocument()
        document.setHtml(self._report_html())
        document.print_(printer)

    def print_report(self):
        if not self._ensure_current_report():
            return
        try:
            self._send_to_printer()
        except Exception as exc:
            self._show_action_error(
                "Impression impossible",
                "Le rapport n'a pas ete imprime. Verifiez l'imprimante puis touchez Imprimer pour reessayer.",
                exc,
            )
            return
        QMessageBox.information(self, "Impression", "Rapport envoye a l'imprimante.")

    def show_artisan_stats(self):
        if not self.artisan_breakdown_data:
            dlg = QDialog(self)
            dlg.setWindowTitle("Information")
            l = QVBoxLayout(dlg)
            l.addWidget(QLabel("Aucune réparation livrée pour cette période."))
            dlg.exec()
            return
            
        dlg = ArtisanStatsDialog(self.artisan_breakdown_data, self)
        dlg.exec()

    def refresh_data(self):
        self.generate_report()
