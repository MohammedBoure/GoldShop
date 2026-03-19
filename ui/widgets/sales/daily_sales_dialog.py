# ui/widgets/sales/daily_sales_dialog.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton,
    QMessageBox, QLabel, QDialog, QCheckBox  # 🟢 أضفنا QCheckBox هنا
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor
import qtawesome as qta
from datetime import datetime
from PySide6.QtPrintSupport import QPrinter

from ui.tools.invoice_generator import generate_invoice_pdf

class DailySalesDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("📜 Ventes d'Aujourd'hui (مبيعات اليوم)")
        self.resize(850, 500)
        self.setStyleSheet("QDialog { background-color: #f8f9fa; }")
        self.init_ui()
        self.load_sales()

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # 🟢 القسم العلوي: العنوان + خيار التخفيض
        top_layout = QHBoxLayout()
        
        lbl_title = QLabel("Liste des ventes de la journée courante")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c3e50;")
        top_layout.addWidget(lbl_title)
        
        top_layout.addStretch() # لدفع الـ Checkbox إلى أقصى اليمين
        
        # خيار إظهار التخفيض (تصميم مناسب للمس)
        self.chk_show_discount = QCheckBox(" Afficher Remise sur Facture")
        self.chk_show_discount.setChecked(True) # مفعل افتراضياً
        self.chk_show_discount.setCursor(Qt.PointingHandCursor)
        self.chk_show_discount.setStyleSheet("""
            QCheckBox { 
                font-size: 16px; font-weight: bold; color: #2980b9; 
                padding: 5px; background-color: white; 
                border: 2px solid #bdc3c7; border-radius: 8px;
            }
            QCheckBox::indicator { width: 24px; height: 24px; } /* تكبير المربع للمس */
            QCheckBox:hover { border-color: #3498db; }
        """)
        top_layout.addWidget(self.chk_show_discount)
        
        layout.addLayout(top_layout)
        layout.addSpacing(10)
        
        # الجدول
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["N° Vente", "Heure", "Client", "Total Brut", "Payé", "Actions"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Fixed)
        self.table.setColumnWidth(5, 120)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setStyleSheet("""
            QTableWidget { font-size: 15px; background-color: white; border: 1px solid #bdc3c7; border-radius: 6px;}
            QHeaderView::section { background-color: #ecf0f1; font-weight: bold; padding: 10px; color: #2c3e50;}
        """)
        layout.addWidget(self.table)
        
        # زر الإغلاق
        btn_close = QPushButton(" Fermer")
        btn_close.setIcon(qta.icon("fa5s.times", color="white"))
        btn_close.setFixedHeight(45)
        btn_close.setStyleSheet("background-color: #7f8c8d; color: white; font-weight: bold; border-radius: 8px; font-size: 15px;")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

    def load_sales(self):
        self.table.setRowCount(0)
        # جلب مبيعات اليوم الحالي فقط
        today = datetime.now().strftime('%Y-%m-%d')
        sales = self.manager.sales.get_all_sales(start_date=today, end_date=today)
        
        for i, sale in enumerate(sales):
            self.table.insertRow(i)
            
            it_id = QTableWidgetItem(f"#{sale['id']:05d}")
            it_id.setTextAlignment(Qt.AlignCenter)
            
            time_str = sale['sale_date'].strftime('%H:%M') if hasattr(sale['sale_date'], 'strftime') else str(sale['sale_date'])
            it_time = QTableWidgetItem(time_str)
            it_time.setTextAlignment(Qt.AlignCenter)
            
            it_client = QTableWidgetItem(sale.get('client_name') or 'Passager')
            
            total = float(sale.get('final_amount') or 0)
            paid = float(sale.get('paid_amount') or 0)
            
            it_total = QTableWidgetItem(f"{total:,.2f} DA")
            it_total.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_total.setFont(QFont("", 11, QFont.Bold))
            
            it_paid = QTableWidgetItem(f"{paid:,.2f} DA")
            it_paid.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_paid.setForeground(QColor("#27ae60"))
            it_paid.setFont(QFont("", 11, QFont.Bold))
            
            self.table.setItem(i, 0, it_id)
            self.table.setItem(i, 1, it_time)
            self.table.setItem(i, 2, it_client)
            self.table.setItem(i, 3, it_total)
            self.table.setItem(i, 4, it_paid)
            
            # الأزرار (طباعة وترجيع فقط)
            btn_widget = QWidget()
            btn_lay = QHBoxLayout(btn_widget)
            btn_lay.setContentsMargins(5, 2, 5, 2)
            btn_lay.setSpacing(10)
            
            btn_print = QPushButton()
            btn_print.setIcon(qta.icon("fa5s.print", color="white"))
            btn_print.setFixedSize(40, 40)
            btn_print.setStyleSheet("background-color: #34495e; border-radius: 6px;")
            btn_print.setToolTip("Imprimer la facture")
            btn_print.clicked.connect(lambda checked=False, s_id=sale['id']: self.print_sale(s_id))
            
            btn_retour = QPushButton()
            btn_retour.setIcon(qta.icon("fa5s.undo", color="white"))
            btn_retour.setFixedSize(40, 40)
            btn_retour.setStyleSheet("background-color: #e74c3c; border-radius: 6px;")
            btn_retour.setToolTip("Annuler la vente (Retour total)")
            btn_retour.clicked.connect(lambda checked=False, s_id=sale['id']: self.retour_sale(s_id))
            
            btn_lay.addWidget(btn_print)
            btn_lay.addWidget(btn_retour)
            
            self.table.setCellWidget(i, 5, btn_widget)

    def print_sale(self, sale_id):
        details = self.manager.sales.get_sale_details(sale_id)
        if not details:
            QMessageBox.warning(self, "Erreur", "Détails introuvables.")
            return
            
        client_name = details.get('client_name') or 'Passager'
        total_brut = float(details.get('total_amount') or 0)
        discount = float(details.get('discount') or 0)
        net = float(details.get('final_amount') or 0)
        paid = float(details.get('paid_amount') or 0)
        remainder = max(0.0, net - paid)
        
        items = []
        
        # 🟢 التوزيع التلقائي للمبلغ المدفوع على القطع لكي يظهر بشكل صحيح في جدول الفاتورة
        remaining_paid = paid
        
        for row in details.get('items', []):
            sold_weight = float(row.get('sold_weight') or 0)
            sold_price = float(row.get('sold_price') or 0)
            
            # توزيع المبلغ: إذا كان المبلغ المتبقي يغطي ثمن القطعة نخصصه لها، وإلا نعطيها ما تبقى
            if remaining_paid >= sold_price:
                allocated = sold_price
                remaining_paid -= sold_price
            else:
                allocated = remaining_paid
                remaining_paid = 0
                
            items.append({
                'name': row.get('item_name') or 'Article',
                'item_type': 'WEIGHT' if sold_weight > 0 else 'PIECE', 
                'cart_sold_weight': sold_weight,
                'cart_sold_qty': 1, 
                'cart_line_total': sold_price,
                'allocated_payment': allocated  # 🟢 تمرير المبلغ المخصص الصحيح بدلاً من السعر الكلي
            })
        
        # 🟢 جلب حالة الـ Checkbox وتمريرها للدالة
        show_disc = self.chk_show_discount.isChecked()
        
        generate_invoice_pdf(
            sale_id, client_name, items, total_brut, discount, net, paid, remainder, 
            show_discount=show_disc
        )
    def retour_sale(self, sale_id):
        # تأكيد الإلغاء والترجيع
        reply = QMessageBox.question(self, "Annuler Vente", 
                                     f"Voulez-vous vraiment annuler la vente #{sale_id:05d} et remettre TOUS les articles en stock ?",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.Yes:
            if self.manager.sales.delete_sale(sale_id):
                QMessageBox.information(self, "Succès", "La vente a été annulée et les articles retournés au stock avec succès.")
                self.load_sales() # تحديث الجدول
            else:
                QMessageBox.warning(self, "Erreur", "Impossible d'annuler la vente.")