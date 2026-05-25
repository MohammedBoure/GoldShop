# ui\widgets\sales\sales\payment_history_dialog.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLabel, QFrame
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor
import qtawesome as qta


class PaymentHistoryDialog(QDialog):
    """
    نافذة مستقلة لعرض السجل الكامل للـ Versements (الدفعات) الخاصة بفاتورة معينة.
    """
    def __init__(self, sale_id: int, manager, parent=None):
        super().__init__(parent)
        self.sale_id = sale_id
        self.manager = manager
        
        # جلب تفاصيل الفاتورة بما في ذلك الدفعات
        self.sale_details = self.manager.sales.get_sale_details(sale_id)
        self.payments = self.sale_details.get('payments_history', []) if self.sale_details else []
        
        self.setWindowTitle(f"Historique des Versements - Vente #{sale_id:05d}")
        self.resize(750, 450)
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QTableWidget { 
                border: 1px solid #e0e0e0; border-radius: 6px; 
                background-color: white; font-size: 14px; color: #2c3e50;
            }
            QHeaderView::section { 
                background-color: #f8f9fa; color: #7f8c8d; border: none;
                border-bottom: 2px solid #eee; font-weight: bold; padding: 10px;
            }
        """)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # 1. العنوان (Header)
        header_layout = QHBoxLayout()
        lbl_title = QLabel(f"📜 Détails des paiements pour la Vente #{self.sale_id:05d}")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c3e50;")
        
        client_name = (self.sale_details or {}).get('client_name') or 'Passager'
        lbl_client = QLabel(f"Client : {client_name}")
        lbl_client.setStyleSheet("font-size: 16px; font-weight: bold; color: #2980b9;")
        
        header_layout.addWidget(lbl_title)
        header_layout.addStretch()
        header_layout.addWidget(lbl_client)
        layout.addLayout(header_layout)

        # 2. الجدول
        self.table = QTableWidget(len(self.payments), 5)
        self.table.setHorizontalHeaderLabels(["N° Opération", "Date", "Montant", "Poids Équiv.", "Observation"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setFocusPolicy(Qt.NoFocus)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Stretch) # تكبير عمود الملاحظات

        total_paid = 0.0
        total_weight = 0.0

        for row, p in enumerate(self.payments):
            # المعرف (ID)
            pay_id = p.get('id', 'N/A')
            operation_number = str(p.get('operation_number') or '').strip()
            id_text = f"{operation_number}\nPaiement #{pay_id}" if operation_number else f"#{pay_id}"
            it_id = QTableWidgetItem(id_text)
            it_id.setTextAlignment(Qt.AlignCenter)
            it_id.setFont(QFont("", 11, QFont.Bold))
            it_id.setForeground(QColor("#7f8c8d"))
            
            # التاريخ
            date_val = p.get('payment_date', '')
            date_str = date_val.strftime('%Y-%m-%d %H:%M') if hasattr(date_val, 'strftime') else str(date_val)
            it_date = QTableWidgetItem(date_str)
            it_date.setTextAlignment(Qt.AlignCenter)
            
            # المبلغ
            amount = float(p.get('amount') or 0)
            total_paid += amount
            it_amt = QTableWidgetItem(f"{amount:,.2f} DA")
            it_amt.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_amt.setFont(QFont("", 12, QFont.Bold))
            it_amt.setForeground(QColor("#27ae60"))
            
            # الوزن
            weight = float(p.get('weight') or 0)
            total_weight += weight
            it_w = QTableWidgetItem(f"{weight:.3f} g" if weight > 0 else "-")
            it_w.setTextAlignment(Qt.AlignCenter)
            it_w.setFont(QFont("", 12, QFont.Bold))
            it_w.setForeground(QColor("#2980b9"))
            
            # الملاحظة
            it_note = QTableWidgetItem(str(p.get('note') or ''))
            
            self.table.setItem(row, 0, it_id)
            self.table.setItem(row, 1, it_date)
            self.table.setItem(row, 2, it_amt)
            self.table.setItem(row, 3, it_w)
            self.table.setItem(row, 4, it_note)
            self.table.setRowHeight(row, 58 if operation_number else 45)

        layout.addWidget(self.table)

        # 3. المجاميع (Footer Summary)
        summary_frame = QFrame()
        summary_frame.setStyleSheet("background-color: #f8f9fa; border-radius: 6px; border: 1px solid #eee;")
        sl = QHBoxLayout(summary_frame)
        
        lbl_tot_amt = QLabel(f"Total Payé : {total_paid:,.2f} DA")
        lbl_tot_amt.setStyleSheet("font-size: 16px; font-weight: bold; color: #27ae60;")
        
        lbl_tot_w = QLabel(f"Total Poids : {total_weight:.3f} g")
        lbl_tot_w.setStyleSheet("font-size: 16px; font-weight: bold; color: #2980b9;")
        
        sl.addWidget(lbl_tot_amt)
        sl.addStretch()
        sl.addWidget(lbl_tot_w)
        layout.addWidget(summary_frame)

        # 4. أزرار التحكم
        btn_layout = QHBoxLayout()
        
        btn_print = QPushButton(" Imprimer Reçu d'Acompte")
        btn_print.setIcon(qta.icon("fa5s.file-invoice-dollar", color="white"))
        btn_print.setFixedHeight(45)
        btn_print.setCursor(Qt.PointingHandCursor)
        btn_print.setStyleSheet("""
            QPushButton {
                background-color: #8e44ad; color: white; font-weight: bold;
                border-radius: 8px; padding: 0 20px; font-size: 14px;
            }
            QPushButton:hover { background-color: #9b59b6; }
        """)
        # نطلب من النافذة الأم (DailySalesDialog) طباعة الوصل
        btn_print.clicked.connect(self.print_receipt_via_parent)
        
        btn_close = QPushButton(" Fermer")
        btn_close.setFixedHeight(45)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #95a5a6; color: white; font-weight: bold;
                border-radius: 8px; padding: 0 20px; font-size: 14px;
            }
            QPushButton:hover { background-color: #7f8c8d; }
        """)
        btn_close.clicked.connect(self.accept)
        
        btn_layout.addWidget(btn_print)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_close)
        
        layout.addLayout(btn_layout)

    def print_receipt_via_parent(self):
        # استدعاء دالة الطباعة الموجودة في النافذة الرئيسية
        if self.parent() and hasattr(self.parent(), 'print_versement_receipt'):
            self.parent().print_versement_receipt(self.sale_id)
