# ui/widgets/sales/sales_history.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QSplitter, QDateEdit, 
    QComboBox, QGroupBox, QTabWidget, QAbstractItemView
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont, QIcon
import qtawesome as qta
import datetime

class SalesHistoryTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        # ==========================================
        # 1. Filtres (الفلاتر)
        # ==========================================
        filter_layout = QHBoxLayout()
        
        filter_layout.addWidget(QLabel("Du :"))
        self.date_from = QDateEdit(QDate.currentDate().addDays(-30))
        self.date_from.setCalendarPopup(True)
        filter_layout.addWidget(self.date_from)
        
        filter_layout.addWidget(QLabel("Au :"))
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        filter_layout.addWidget(self.date_to)
        
        btn_search = QPushButton(" Rechercher")
        btn_search.setIcon(qta.icon("fa5s.search", color="white"))
        btn_search.setStyleSheet("background-color: #3498db; color: white; padding: 5px 15px; border-radius: 4px; font-weight: bold;")
        btn_search.clicked.connect(self.load_sales)
        filter_layout.addWidget(btn_search)
        
        filter_layout.addStretch()
        layout.addLayout(filter_layout)

        # ==========================================
        # 2. Master-Detail View (نظام العرض المزدوج)
        # ==========================================
        splitter = QSplitter(Qt.Vertical)
        
        # A. Master Table (جدول الفواتير)
        master_group = QGroupBox("Liste des Ventes (Factures)")
        master_layout = QVBoxLayout(master_group)
        
        self.table_sales = QTableWidget()
        cols_sales = ["N° Vente", "Date", "Client", "Total (DA)", "Bénéfice (DA)", "Payé (Équiv. DA)", "Reste (DA)", "État"]
        self.table_sales.setColumnCount(len(cols_sales))
        self.table_sales.setHorizontalHeaderLabels(cols_sales)
        self.table_sales.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_sales.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table_sales.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_sales.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_sales.setAlternatingRowColors(True)
        self.table_sales.itemSelectionChanged.connect(self.on_sale_selected)
        
        master_layout.addWidget(self.table_sales)
        splitter.addWidget(master_group)
        
        # B. Detail Tabs (تبويبات التفاصيل: القطع + الدفعات)
        self.tabs_detail = QTabWidget()
        self.tabs_detail.setStyleSheet("QTabBar::tab { font-weight: bold; padding: 8px 20px; }")

        # --- Tab 1: Articles Vendus (القطع المباعة) ---
        self.tab_items = QWidget()
        tab_items_layout = QVBoxLayout(self.tab_items)
        
        self.table_items = QTableWidget()
        # [جديد] إضافة عمود التكلفة الافتتاحية في جدول تفاصيل المبيعات
        cols_items = ["Code-barres", "Article", "Poids (g)", "Coût Initial", "Coût (A la Vente)", "Prix Vendu", "Bénéfice Ligne"]
        self.table_items.setColumnCount(len(cols_items))
        self.table_items.setHorizontalHeaderLabels(cols_items)
        self.table_items.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_items.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_items.setAlternatingRowColors(True)
        
        tab_items_layout.addWidget(self.table_items)
        self.tabs_detail.addTab(self.tab_items, "📦 Articles Vendus")

        # --- Tab 2: Détails des Paiements (تفاصيل عمليات الدفع) ---
        self.tab_payments = QWidget()
        tab_payments_layout = QVBoxLayout(self.tab_payments)
        
        self.table_payments = QTableWidget()
        cols_payments = ["Devise (Code)", "Nom de la Devise", "Montant Encaissé"]
        self.table_payments.setColumnCount(len(cols_payments))
        self.table_payments.setHorizontalHeaderLabels(cols_payments)
        self.table_payments.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_payments.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_payments.setAlternatingRowColors(True)
        
        tab_payments_layout.addWidget(self.table_payments)
        self.tabs_detail.addTab(self.tab_payments, "💳 Détails des Paiements")

        splitter.addWidget(self.tabs_detail)
        layout.addWidget(splitter)

        # التحميل الأولي
        self.load_sales()

    def load_sales(self):
        d_from = self.date_from.date().toPython()
        d_to = self.date_to.date().toPython()
        
        query = """
            SELECT s.id, s.sale_date, c.name as client_name, 
                   s.final_amount, s.total_cost, s.paid_amount, s.remaining_amount, s.payment_status
            FROM Sales s
            LEFT JOIN Clients c ON s.client_id = c.id
            WHERE DATE(s.sale_date) >= %s AND DATE(s.sale_date) <= %s
            ORDER BY s.sale_date DESC
        """
        
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, (d_from, d_to))
                sales = cursor.fetchall()
                
            self.table_sales.setRowCount(0)
            for r, sale in enumerate(sales):
                self.table_sales.insertRow(r)
                
                self.table_sales.setItem(r, 0, QTableWidgetItem(str(sale['id'])))
                self.table_sales.setItem(r, 1, QTableWidgetItem(str(sale['sale_date'])))
                self.table_sales.setItem(r, 2, QTableWidgetItem(sale['client_name'] or "Client Passager"))
                
                # Total
                final_amount = float(sale['final_amount'] or 0)
                self.table_sales.setItem(r, 3, QTableWidgetItem(f"{final_amount:,.2f}"))
                
                # Bénéfice (الفائدة)
                total_cost = float(sale['total_cost'] or 0)
                paid_amt = float(sale['paid_amount'] or 0)
                
                # حساب نسبة الدفع
                ratio = (paid_amt / final_amount) if final_amount > 0 else 1.0
                ratio = min(1.0, max(0.0, ratio)) # حماية من تخطي 100%
                
                # الربح الفعلي
                profit = (final_amount - total_cost) * ratio
                profit_item = QTableWidgetItem(f"{profit:,.2f}")
                profit_item.setForeground(QColor("#27ae60") if profit >= 0 else QColor("#c0392b"))
                profit_item.setFont(QFont("Arial", 10, QFont.Bold))
                self.table_sales.setItem(r, 4, profit_item)
                
                # Payé (المبلغ المدفوع بالدينار كمعادل)
                self.table_sales.setItem(r, 5, QTableWidgetItem(f"{float(sale['paid_amount'] or 0):,.2f}"))
                
                # Reste
                rem = float(sale['remaining_amount'] or 0)
                rem_item = QTableWidgetItem(f"{rem:,.2f}")
                if rem > 0: rem_item.setForeground(QColor("#c0392b"))
                self.table_sales.setItem(r, 6, rem_item)
                
                # État
                st = sale['payment_status']
                if st == 'Paid':
                    st_text = "Payé"
                    st_color = "#27ae60"
                elif st == 'Partial':
                    st_text = "Partiel"
                    st_color = "#f39c12"
                else:
                    st_text = "Non Payé"
                    st_color = "#c0392b"
                    
                st_item = QTableWidgetItem(st_text)
                st_item.setForeground(QColor(st_color))
                st_item.setFont(QFont("Arial", 10, QFont.Bold))
                self.table_sales.setItem(r, 7, st_item)
                
                # حفظ المعرف
                self.table_sales.item(r, 0).setData(Qt.UserRole, sale['id'])
                
            self.table_items.setRowCount(0)
            self.table_payments.setRowCount(0)
            
        except Exception as e:
            print(f"Erreur chargement ventes: {e}")

    def on_sale_selected(self):
        selected = self.table_sales.selectedItems()
        if not selected: return
        
        row = selected[0].row()
        sale_id = self.table_sales.item(row, 0).data(Qt.UserRole)
        
        self.load_sale_items(sale_id)
        self.load_sale_payments(sale_id)

    def load_sale_items(self, sale_id):
        query = """
            SELECT si.*, i.name as product_name, i.barcode, i.initial_cost,
                   s.final_amount, s.paid_amount
            FROM SaleItems si
            LEFT JOIN Inventory i ON si.inventory_id = i.id
            JOIN Sales s ON si.sale_id = s.id
            WHERE si.sale_id = %s
        """
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, (sale_id,))
                items = cursor.fetchall()
            
            self.table_items.setRowCount(0)
            for r, item in enumerate(items):
                self.table_items.insertRow(r)
                
                self.table_items.setItem(r, 0, QTableWidgetItem(item.get('barcode') or "-"))
                self.table_items.setItem(r, 1, QTableWidgetItem(item.get('product_name') or "Article Supprimé"))
                
                weight = float(item.get('sold_weight') or 0)
                self.table_items.setItem(r, 2, QTableWidgetItem(f"{weight:.3f}"))
                
                # [جديد] التكلفة الافتتاحية وقت الشراء
                initial_cost = float(item.get('initial_cost') or item.get('cost_price') or 0)
                ic_item = QTableWidgetItem(f"{initial_cost:,.2f} DA")
                ic_item.setForeground(QColor("#7d6608")) # لون مميز
                self.table_items.setItem(r, 3, ic_item)
                
                # التكلفة وقت البيع (التي تم حفظها في الفاتورة)
                cost = float(item.get('cost_price') or 0)
                self.table_items.setItem(r, 4, QTableWidgetItem(f"{cost:,.2f} DA"))
                
                # سعر البيع النهائي
                price = float(item.get('sold_price') or 0)
                price_item = QTableWidgetItem(f"{price:,.2f} DA")
                price_item.setForeground(QColor("#2980b9"))
                self.table_items.setItem(r, 5, price_item)
                
                # حساب النسبة من الفاتورة الأم
                f_amt = float(item.get('final_amount') or 0)
                p_amt = float(item.get('paid_amount') or 0)
                ratio = (p_amt / f_amt) if f_amt > 0 else 1.0
                ratio = min(1.0, max(0.0, ratio))

                # الربح المحقق للقطعة (سعر البيع - التكلفة) × النسبة
                item_profit = (price - cost) * ratio
                profit_widget = QTableWidgetItem(f"{item_profit:,.2f} DA")
                profit_widget.setForeground(QColor("#27ae60") if item_profit >= 0 else QColor("#c0392b"))
                profit_widget.setFont(QFont("Arial", 10, QFont.Bold))
                
                self.table_items.setItem(r, 6, profit_widget)

        except Exception as e:
            print(f"Erreur détails articles: {e}")

    def load_sale_payments(self, sale_id):
        """جلب عمليات الدفع المرتبطة بالفاتورة بكل العملات"""
        query = """
            SELECT mt.amount, c.code, c.name as currency_name
            FROM MoneyTransactions mt
            JOIN Currencies c ON mt.currency_id = c.id
            WHERE mt.related_sale_id = %s AND mt.transaction_type = 'SALE'
        """
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, (sale_id,))
                payments = cursor.fetchall()
                
            self.table_payments.setRowCount(0)
            for r, p in enumerate(payments):
                self.table_payments.insertRow(r)
                
                code = p['code']
                self.table_payments.setItem(r, 0, QTableWidgetItem(code))
                self.table_payments.setItem(r, 1, QTableWidgetItem(p['currency_name']))
                
                # تنسيق المبلغ بناءً على نوع العملة
                amount = float(p['amount'])
                if code in ['OR', 'ARG']:  # إذا كانت العملة ذهب أو فضة نعرضها بالغرام (3 فواصل)
                    amount_str = f"{amount:.3f} g"
                else:                      # العملات النقدية (فاصلتين)
                    amount_str = f"{amount:,.2f}"
                    
                amount_item = QTableWidgetItem(amount_str)
                amount_item.setFont(QFont("Arial", 10, QFont.Bold))
                amount_item.setForeground(QColor("#2980b9"))
                self.table_payments.setItem(r, 2, amount_item)

        except Exception as e:
            print(f"Erreur paiements vente: {e}") 