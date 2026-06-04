# ui/widgets/sales/sales_history.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QSplitter, QDateEdit, QLineEdit,
    QComboBox, QGroupBox, QTabWidget, QAbstractItemView
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont, QIcon
import qtawesome as qta
import datetime

from ui.deferred_loading import defer_initial_load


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
        self.date_from.dateChanged.connect(self.load_sales)
        filter_layout.addWidget(self.date_from)
        
        filter_layout.addWidget(QLabel("Au :"))
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        self.date_to.dateChanged.connect(self.load_sales)
        filter_layout.addWidget(self.date_to)
        
        # 🟢 شريط البحث الذكي
        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 N° Vente ou Client...")
        self.inp_search.setFixedWidth(200)
        self.inp_search.setStyleSheet("padding: 4px 8px; border: 1px solid #bdc3c7; border-radius: 4px; font-size: 13px; background-color: #fff;")
        self.inp_search.textChanged.connect(self.load_sales) # تم التصحيح إلى load_sales
        filter_layout.addWidget(self.inp_search)

        self.btn_refresh = QPushButton(" Actualiser")
        self.btn_refresh.clicked.connect(self.load_sales) # تم إضافة الربط لزر التحديث
        
        filter_layout.addStretch()
        layout.addLayout(filter_layout)

        # ==========================================
        # --- NOUVEAU: Dashboard Résumé (شريط الإحصائيات) ---
        # ==========================================
        self.summary_group = QGroupBox("📊 Résumé de la Période (Statistiques)")
        self.summary_group.setStyleSheet("""
            QGroupBox { font-size: 14px; font-weight: bold; color: #2c3e50; border: 1px solid #dcdde1; border-radius: 6px; margin-top: 5px; margin-bottom: 5px; background-color: #fdfefe;} 
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #2980b9;}
        """)
        summary_layout = QHBoxLayout(self.summary_group)
        
        # Widget Poids (الوزن)
        self.lbl_tot_weight = QLabel("<b>📦 Poids Total Sorti :</b><br>0.000 g")
        self.lbl_tot_weight.setStyleSheet("font-size: 14px; color: #d35400; padding: 10px; background-color: #fdf2e9; border-radius: 6px; border: 1px solid #fad7a1;")
        
        # Widget Argent (المال)
        self.lbl_tot_money = QLabel("<b>💰 Total Encaissé :</b><br>0.00 DA")
        self.lbl_tot_money.setStyleSheet("font-size: 14px; color: #27ae60; padding: 10px; background-color: #eafaf1; border-radius: 6px; border: 1px solid #a9dfbf;")
        
        summary_layout.addWidget(self.lbl_tot_weight)
        summary_layout.addWidget(self.lbl_tot_money, stretch=1)
        
        layout.addWidget(self.summary_group)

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
        defer_initial_load(self, self.refresh_data)

    def refresh_data(self):
        self.load_sales()

    def open_specific_sale(self, sale_id):
        """Navigate directly to a specific sale by its ID"""
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT sale_date FROM Sales WHERE id = %s", (sale_id,))
                result = cursor.fetchone()
                
            if result and result['sale_date']:
                sale_date = result['sale_date'].date()
                qdate = QDate(sale_date.year, sale_date.month, sale_date.day)
                
                self.date_from.setDate(qdate.addDays(-1))
                self.date_to.setDate(qdate.addDays(1))
                
                self.load_sales()
                
                for row in range(self.table_sales.rowCount()):
                    item = self.table_sales.item(row, 0)
                    if item and item.data(Qt.UserRole) == sale_id:
                        self.table_sales.selectRow(row)
                        self.table_sales.scrollToItem(item)
                        break
                        
        except Exception as e:
            print(f"Error opening specific sale {sale_id}: {e}")

    def load_sales(self):
        d_from = self.date_from.date().toString("yyyy-MM-dd")
        d_to = self.date_to.date().toString("yyyy-MM-dd")
        search_val = self.inp_search.text().strip()
        
        # 🟢 بناء فلتر البحث
        filter_sql = ""
        params = []
        
        if search_val:
            if search_val.isdigit():
                # إذا أدخل رقم: البحث برقم الفاتورة مباشرة (نتجاهل التاريخ) أو باسم الزبون
                filter_sql = " AND (s.id = %s OR (DATE(s.sale_date) BETWEEN %s AND %s AND c.name LIKE %s)) "
                params = [int(search_val), d_from, d_to, f"%{search_val}%"]
            else:
                # إذا أدخل اسم: البحث باسم الزبون في إطار التاريخ المحدد
                filter_sql = " AND DATE(s.sale_date) BETWEEN %s AND %s AND c.name LIKE %s "
                params = [d_from, d_to, f"%{search_val}%"]
        else:
            filter_sql = " AND DATE(s.sale_date) BETWEEN %s AND %s "
            params = [d_from, d_to]

        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # =========================================================
                # --- 1. CALCUL DU DASHBOARD (حساب الإحصائيات العلوية) ---
                # =========================================================
                
                query_weight = f"""
                    SELECT SUM(COALESCE(si.sold_weight, 0)) as w 
                    FROM SaleItems si
                    JOIN Sales s ON si.sale_id = s.id
                    LEFT JOIN Clients c ON s.client_id = c.id
                    WHERE 1=1 {filter_sql}
                """
                cursor.execute(query_weight, tuple(params))
                res_w = cursor.fetchone()
                tot_w = float(res_w['w']) if res_w and res_w['w'] else 0.0
                
                if tot_w == 0.0:
                    query_weight_fb = f"""
                        SELECT SUM(COALESCE(s.total_weight, 0)) as w 
                        FROM Sales s 
                        LEFT JOIN Clients c ON s.client_id = c.id
                        WHERE 1=1 {filter_sql}
                    """
                    cursor.execute(query_weight_fb, tuple(params))
                    res_w2 = cursor.fetchone()
                    tot_w = float(res_w2['w']) if res_w2 and res_w2['w'] else 0.0

                self.lbl_tot_weight.setText(f"<b>📦 Poids Total Sorti :</b><br><span style='font-size: 18px; font-weight: 900;'>{tot_w:.3f} g</span>")

                query_money = f"""
                    SELECT curr.code, curr.exchange_rate, SUM(mt.amount) as tot_amt
                    FROM MoneyTransactions mt
                    JOIN Currencies curr ON mt.currency_id = curr.id
                    JOIN Sales s ON mt.related_sale_id = s.id
                    LEFT JOIN Clients c ON s.client_id = c.id
                    WHERE mt.transaction_type = 'SALE' AND mt.amount > 0 {filter_sql}
                    GROUP BY curr.code, curr.exchange_rate
                """
                cursor.execute(query_money, tuple(params))
                money_in = cursor.fetchall()
                
                global_base_total = 0.0
                money_details = []
                
                for m in money_in:
                    code = m['code']
                    amt = float(m['tot_amt'] or 0)
                    rate = float(m['exchange_rate'] or 1)
                    base_value = amt * rate 
                    global_base_total += base_value
                    
                    if code in ['OR', 'ARG']:
                        money_details.append(f"<b>{code}:</b> {amt:.3f}g <i>(≈ {base_value:,.2f} DA)</i>")
                    elif code == 'DZD':
                        money_details.append(f"<b>DZD:</b> {amt:,.2f} DA")
                    else:
                        money_details.append(f"<b>{code}:</b> {amt:,.2f} <i>(≈ {base_value:,.2f} DA)</i>")
                
                details_str = " | ".join(money_details) if money_details else "0.00 DA"
                
                self.lbl_tot_money.setText(
                    f"<div style='line-height: 1.4;'>"
                    f"<span style='color:#2c3e50;'><b>💰 Équivalent Global :</b></span> <span style='font-size: 18px; font-weight: 900;'>{global_base_total:,.2f} DA</span><br>"
                    f"<span style='font-size: 12px; color: #27ae60;'>Détails : {details_str}</span>"
                    f"</div>"
                )
                
                # =========================================================
                # --- 2. CHARGEMENT DES VENTES (تحميل جدول الفواتير) ---
                # =========================================================
                if search_val:
                    if search_val.isdigit():
                        sales_filter_sql = """
                            AND (
                                s.id = %s
                                OR (
                                    (
                                        DATE(s.sale_date) BETWEEN %s AND %s
                                        OR cp_activity.sale_id IS NOT NULL
                                        OR cvp_activity.sale_id IS NOT NULL
                                        OR mt_activity.sale_id IS NOT NULL
                                    )
                                    AND c.name LIKE %s
                                )
                            )
                        """
                        sales_params = [int(search_val), d_from, d_to, f"%{search_val}%"]
                    else:
                        sales_filter_sql = """
                            AND (
                                DATE(s.sale_date) BETWEEN %s AND %s
                                OR cp_activity.sale_id IS NOT NULL
                                OR cvp_activity.sale_id IS NOT NULL
                                OR mt_activity.sale_id IS NOT NULL
                            )
                            AND c.name LIKE %s
                        """
                        sales_params = [d_from, d_to, f"%{search_val}%"]
                else:
                    sales_filter_sql = """
                        AND (
                            DATE(s.sale_date) BETWEEN %s AND %s
                            OR cp_activity.sale_id IS NOT NULL
                            OR cvp_activity.sale_id IS NOT NULL
                            OR mt_activity.sale_id IS NOT NULL
                        )
                    """
                    sales_params = [d_from, d_to]

                query_sales = f"""
                    SELECT s.id, s.sale_date, c.name as client_name,
                           CASE
                               WHEN DATE(s.sale_date) BETWEEN %s AND %s THEN s.sale_date
                               ELSE COALESCE(cp_activity.last_payment_date, cvp_activity.last_payment_date, mt_activity.last_transaction_date, s.sale_date)
                           END AS activity_date,
                           s.final_amount, s.total_cost, s.paid_amount, s.remaining_amount, s.payment_status
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                    LEFT JOIN (
                        SELECT sale_id, MAX(payment_date) AS last_payment_date
                        FROM ClientPayments
                        WHERE sale_id IS NOT NULL
                          AND payment_date >= %s
                          AND payment_date < DATE_ADD(%s, INTERVAL 1 DAY)
                        GROUP BY sale_id
                    ) cp_activity ON cp_activity.sale_id = s.id
                    LEFT JOIN (
                        SELECT COALESCE(v.linked_sale_id, s_source.id) AS sale_id,
                               MAX(cvp.payment_date) AS last_payment_date
                        FROM ClientVersementPayments cvp
                        JOIN ClientVersements v ON v.id = cvp.versement_id
                        LEFT JOIN Sales s_source ON s_source.source_versement_id = v.id
                        WHERE COALESCE(v.linked_sale_id, s_source.id) IS NOT NULL
                          AND cvp.payment_date >= %s
                          AND cvp.payment_date < DATE_ADD(%s, INTERVAL 1 DAY)
                          AND (
                              GREATEST(COALESCE(cvp.amount_base, 0), COALESCE(cvp.amount, 0)) > 0.05
                              OR COALESCE(cvp.paid_weight, 0) > 0.005
                          )
                          AND COALESCE(cvp.source_type, '') <> 'CORRECTION'
                          AND COALESCE(cvp.payment_method, '') <> 'REVERSAL'
                          AND NOT EXISTS (
                              SELECT 1
                              FROM ClientVersementPayments cvp_reversal
                              WHERE cvp_reversal.versement_id = cvp.versement_id
                                AND cvp_reversal.source_type = 'CORRECTION'
                                AND cvp_reversal.payment_method = 'REVERSAL'
                                AND cvp_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp.id, '%')
                              LIMIT 1
                          )
                        GROUP BY COALESCE(v.linked_sale_id, s_source.id)
                    ) cvp_activity ON cvp_activity.sale_id = s.id
                    LEFT JOIN (
                        SELECT related_sale_id AS sale_id, MAX(transaction_date) AS last_transaction_date
                        FROM MoneyTransactions
                        WHERE related_sale_id IS NOT NULL
                          AND amount > 0
                          AND transaction_type IN ('SALE', 'VERSEMENT_CLIENT', 'DEBT_PAYMENT')
                          AND transaction_date >= %s
                          AND transaction_date < DATE_ADD(%s, INTERVAL 1 DAY)
                        GROUP BY related_sale_id
                    ) mt_activity ON mt_activity.sale_id = s.id
                    WHERE 1=1 {sales_filter_sql}
                    ORDER BY activity_date DESC, s.id DESC
                """
                sales_query_params = [d_from, d_to, d_from, d_to, d_from, d_to, d_from, d_to] + sales_params
                cursor.execute(query_sales, tuple(sales_query_params))
                sales = cursor.fetchall()
                
            self.table_sales.setRowCount(0)
            for r, sale in enumerate(sales):
                self.table_sales.insertRow(r)
                
                self.table_sales.setItem(r, 0, QTableWidgetItem(str(sale['id'])))
                self.table_sales.setItem(r, 1, QTableWidgetItem(str(sale['sale_date'])))
                self.table_sales.setItem(r, 2, QTableWidgetItem(sale['client_name'] or "Client Passager"))
                
                final_amount = float(sale['final_amount'] or 0)
                self.table_sales.setItem(r, 3, QTableWidgetItem(f"{final_amount:,.2f}"))
                
                total_cost = float(sale['total_cost'] or 0)
                paid_amt = float(sale['paid_amount'] or 0)
                
                ratio = (paid_amt / final_amount) if final_amount > 0 else 1.0
                ratio = min(1.0, max(0.0, ratio)) 
                
                profit = (final_amount - total_cost) * ratio
                profit_item = QTableWidgetItem(f"{profit:,.2f}")
                profit_item.setForeground(QColor("#27ae60") if profit >= 0 else QColor("#c0392b"))
                profit_item.setFont(QFont("Arial", 10, QFont.Bold))
                self.table_sales.setItem(r, 4, profit_item)
                
                self.table_sales.setItem(r, 5, QTableWidgetItem(f"{float(sale['paid_amount'] or 0):,.2f}"))
                
                rem = float(sale['remaining_amount'] or 0)
                rem_item = QTableWidgetItem(f"{rem:,.2f}")
                if rem > 0: rem_item.setForeground(QColor("#c0392b"))
                self.table_sales.setItem(r, 6, rem_item)
                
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
                
                self.table_sales.item(r, 0).setData(Qt.UserRole, sale['id'])
                
            self.table_items.setRowCount(0)
            self.table_payments.setRowCount(0)
            
        except Exception as e:
            import traceback
            traceback.print_exc()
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
                
                initial_cost = float(item.get('initial_cost') or item.get('cost_price') or 0)
                ic_item = QTableWidgetItem(f"{initial_cost:,.2f} DA")
                ic_item.setForeground(QColor("#7d6608")) 
                self.table_items.setItem(r, 3, ic_item)
                
                cost = float(item.get('cost_price') or 0)
                self.table_items.setItem(r, 4, QTableWidgetItem(f"{cost:,.2f} DA"))
                
                price = float(item.get('sold_price') or 0)
                price_item = QTableWidgetItem(f"{price:,.2f} DA")
                price_item.setForeground(QColor("#2980b9"))
                self.table_items.setItem(r, 5, price_item)
                
                f_amt = float(item.get('final_amount') or 0)
                p_amt = float(item.get('paid_amount') or 0)
                ratio = (p_amt / f_amt) if f_amt > 0 else 1.0
                ratio = min(1.0, max(0.0, ratio))

                item_profit = (price - cost) * ratio
                profit_widget = QTableWidgetItem(f"{item_profit:,.2f} DA")
                profit_widget.setForeground(QColor("#27ae60") if item_profit >= 0 else QColor("#c0392b"))
                profit_widget.setFont(QFont("Arial", 10, QFont.Bold))
                
                self.table_items.setItem(r, 6, profit_widget)

        except Exception as e:
            print(f"Erreur détails articles: {e}")

    def load_sale_payments(self, sale_id):
        query = """
            SELECT mt.amount, 0 as paid_weight, c.code, c.name as currency_name
            FROM MoneyTransactions mt
            JOIN Currencies c ON mt.currency_id = c.id
            WHERE mt.related_sale_id = %s AND mt.transaction_type = 'SALE'

            UNION ALL

            SELECT
                GREATEST(COALESCE(cvp.amount_base, 0), COALESCE(cvp.amount, 0)) as amount,
                COALESCE(cvp.paid_weight, 0) as paid_weight,
                'DZD' as code,
                CASE
                    WHEN v.versement_type = 'VERSEMENT_POIDS' THEN 'Versement poids'
                    WHEN v.versement_type = 'VERSEMENT_LIBRE' THEN 'Versement libre'
                    ELSE 'Versement sur produit'
                END as currency_name
            FROM ClientVersementPayments cvp
            JOIN ClientVersements v ON v.id = cvp.versement_id
            LEFT JOIN Sales s_source ON s_source.source_versement_id = v.id
            WHERE COALESCE(v.linked_sale_id, s_source.id) = %s
              AND (
                  GREATEST(COALESCE(cvp.amount_base, 0), COALESCE(cvp.amount, 0)) > 0.05
                  OR COALESCE(cvp.paid_weight, 0) > 0.005
              )
              AND COALESCE(cvp.source_type, '') <> 'CORRECTION'
              AND COALESCE(cvp.payment_method, '') <> 'REVERSAL'
              AND NOT EXISTS (
                  SELECT 1
                  FROM ClientVersementPayments cvp_reversal
                  WHERE cvp_reversal.versement_id = cvp.versement_id
                    AND cvp_reversal.source_type = 'CORRECTION'
                    AND cvp_reversal.payment_method = 'REVERSAL'
                    AND cvp_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp.id, '%')
                  LIMIT 1
              )
        """
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, (sale_id, sale_id))
                payments = cursor.fetchall()
                
            self.table_payments.setRowCount(0)
            for r, p in enumerate(payments):
                self.table_payments.insertRow(r)
                
                code = p['code']
                self.table_payments.setItem(r, 0, QTableWidgetItem(code))
                self.table_payments.setItem(r, 1, QTableWidgetItem(p['currency_name']))
                
                amount = float(p['amount'])
                paid_weight = float(p.get('paid_weight') or 0)
                if code in ['OR', 'ARG']:  
                    amount_str = f"{amount:.3f} g"
                elif paid_weight > 0.005:
                    amount_str = f"{amount:,.2f} / {paid_weight:.3f} g"
                else:
                    amount_str = f"{amount:,.2f}"
                    
                amount_item = QTableWidgetItem(amount_str)
                amount_item.setFont(QFont("Arial", 10, QFont.Bold))
                amount_item.setForeground(QColor("#2980b9"))
                self.table_payments.setItem(r, 2, amount_item)

        except Exception as e:
            print(f"Erreur paiements vente: {e}")
