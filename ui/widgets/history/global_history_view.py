# ui/widgets/history/global_history_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QSplitter, QDateEdit, 
    QComboBox, QGroupBox, QTabWidget, QHeaderView, QAbstractItemView
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont, QIcon
import qtawesome as qta
import datetime

# ============================================================
# TAB 1: سجل الجلسات وحركة الأموال (مع كشف الفروقات)
# ============================================================
class SessionHistoryTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        # --- فلاتر البحث ---
        filter_frame = QFrame()
        filter_frame.setStyleSheet("background-color: white; border-radius: 8px; border: 1px solid #e0e0e0; padding: 5px;")
        filter_layout = QHBoxLayout(filter_frame)
        
        filter_layout.addWidget(QLabel("Du:"))
        self.date_from = QDateEdit(QDate.currentDate().addDays(-30))
        self.date_from.setCalendarPopup(True)
        filter_layout.addWidget(self.date_from)
        
        filter_layout.addWidget(QLabel("Au:"))
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        filter_layout.addWidget(self.date_to)
        
        filter_layout.addWidget(QLabel("Utilisateur:"))
        self.combo_user = QComboBox()
        self.combo_user.addItem("Tous", None)
        self._load_users()
        filter_layout.addWidget(self.combo_user)

        btn_refresh = QPushButton(" Actualiser")
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="white"))
        btn_refresh.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold; padding: 6px 15px; border-radius: 5px;")
        btn_refresh.clicked.connect(self.load_sessions_list)
        filter_layout.addWidget(btn_refresh)
        
        filter_layout.addStretch()
        layout.addWidget(filter_frame)

        # --- تقسيم الشاشة (Master-Detail) ---
        splitter = QSplitter(Qt.Vertical)
        
        # 1. جدول الجلسات (Master)
        session_group = QGroupBox("1. Liste des Sessions & Contrôle de Caisse")
        session_layout = QVBoxLayout(session_group)
        
        self.table_sessions = QTableWidget()
        cols_sess = [
            "ID", "Caisse", "Vendeur", "Ouverture", "Fermeture", "État", 
            "Théorique (Sys)", "Physique (Compté)", "Écart (Diff)"
        ]
        self.table_sessions.setColumnCount(len(cols_sess))
        self.table_sessions.setHorizontalHeaderLabels(cols_sess)
        self.table_sessions.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_sessions.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_sessions.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table_sessions.setAlternatingRowColors(True)
        self.table_sessions.itemSelectionChanged.connect(self.on_session_selected)
        
        session_layout.addWidget(self.table_sessions)
        splitter.addWidget(session_group)

        # 2. جدول التفاصيل (Detail)
        details_group = QGroupBox("2. Détails des Opérations (Ventes, Dépenses...)")
        details_layout = QVBoxLayout(details_group)
        
        self.table_details = QTableWidget()
        cols_det = ["Heure", "Type", "Montant", "Devise", "Description", "Réf."]
        self.table_details.setColumnCount(len(cols_det))
        self.table_details.setHorizontalHeaderLabels(cols_det)
        self.table_details.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_details.setAlternatingRowColors(True)
        self.table_details.setEditTriggers(QTableWidget.NoEditTriggers)
        
        details_layout.addWidget(self.table_details)
        splitter.addWidget(details_group)

        layout.addWidget(splitter)
        
        # تحميل أولي
        self.load_sessions_list()

    def _load_users(self):
        try:
            users = self.manager.users.get_all_users()
            for u in users:
                self.combo_user.addItem(u['username'], u['id'])
        except: pass

    def load_sessions_list(self):
        """تحميل الجلسات مع بيانات المطابقة (Reconciliation)"""
        d_from = self.date_from.date().toPython()
        d_to = self.date_to.date().toPython()
        user_id = self.combo_user.currentData()

        query = """
            SELECT 
                rs.id, rs.opened_at, rs.closed_at, rs.status,
                u.username, loc.name as loc_name,
                
                -- بيانات المطابقة من جدول SessionReconciliations
                sr.expected_amount,
                sr.counted_amount,
                (sr.counted_amount - sr.expected_amount) as diff_val

            FROM RegisterSessions rs
            JOIN Users u ON rs.user_id = u.id
            JOIN TreasuryLocations loc ON rs.location_id = loc.id
            -- Left Join لأن الجلسات المفتوحة ليس لها مطابقة بعد
            LEFT JOIN SessionReconciliations sr ON rs.id = sr.session_id AND sr.currency_id = 1
            
            WHERE DATE(rs.opened_at) >= %s AND DATE(rs.opened_at) <= %s
        """
        params = [d_from, d_to]
        
        if user_id:
            query += " AND rs.user_id = %s"
            params.append(user_id)
            
        query += " ORDER BY rs.opened_at DESC"

        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute(query, tuple(params))
                sessions = cursor.fetchall()
                
            self.table_sessions.setRowCount(0)
            for row_idx, sess in enumerate(sessions):
                self.table_sessions.insertRow(row_idx)
                
                # 1. ID
                self.table_sessions.setItem(row_idx, 0, QTableWidgetItem(str(sess['id'])))
                # 2. Caisse
                self.table_sessions.setItem(row_idx, 1, QTableWidgetItem(sess['loc_name']))
                # 3. Vendeur
                self.table_sessions.setItem(row_idx, 2, QTableWidgetItem(sess['username']))
                # 4. Open
                self.table_sessions.setItem(row_idx, 3, QTableWidgetItem(str(sess['opened_at'])))
                # 5. Close
                close_str = str(sess['closed_at']) if sess['closed_at'] else "-"
                self.table_sessions.setItem(row_idx, 4, QTableWidgetItem(close_str))
                
                # 6. Status
                st_item = QTableWidgetItem(sess['status'])
                if sess['status'] == 'OPEN':
                    st_item.setForeground(QColor("#27ae60")) # Green
                    st_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                self.table_sessions.setItem(row_idx, 5, st_item)
                
                # أعمدة المراقبة المالية
                if sess['status'] == 'CLOSED':
                    th_val = float(sess['expected_amount'] or 0)
                    self.table_sessions.setItem(row_idx, 6, QTableWidgetItem(f"{th_val:,.2f}"))
                    
                    rl_val = float(sess['counted_amount'] or 0)
                    self.table_sessions.setItem(row_idx, 7, QTableWidgetItem(f"{rl_val:,.2f}"))
                    
                    diff_val = float(sess['diff_val'] or 0)
                    diff_item = QTableWidgetItem(f"{diff_val:+,.2f}")
                    diff_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                    
                    if diff_val < -0.01: # عجز (أحمر)
                        diff_item.setForeground(QColor("#c0392b"))
                        diff_item.setBackground(QColor("#fadbd8"))
                    elif diff_val > 0.01: # زيادة (أخضر)
                        diff_item.setForeground(QColor("#27ae60"))
                        diff_item.setBackground(QColor("#d4efdf"))
                    else: # مطابق
                        diff_item.setForeground(QColor("black"))
                        
                    self.table_sessions.setItem(row_idx, 8, diff_item)
                else:
                    self.table_sessions.setItem(row_idx, 6, QTableWidgetItem("-"))
                    self.table_sessions.setItem(row_idx, 7, QTableWidgetItem("-"))
                    self.table_sessions.setItem(row_idx, 8, QTableWidgetItem("En cours..."))

                self.table_sessions.item(row_idx, 0).setData(Qt.UserRole, sess['id'])

        except Exception as e:
            print(f"Erreur historique sessions: {e}")

    def on_session_selected(self):
        selected_items = self.table_sessions.selectedItems()
        if not selected_items: return
        
        row = selected_items[0].row()
        session_id = self.table_sessions.item(row, 0).data(Qt.UserRole)
        self.load_session_details(session_id)

    def load_session_details(self, session_id):
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # 1. جلب المعاملات المالية العادية
                query_trans = """
                    SELECT mt.transaction_date as date_time, 
                           mt.transaction_type as type, 
                           mt.amount, 
                           c.code as currency, 
                           mt.description
                    FROM MoneyTransactions mt
                    JOIN Currencies c ON mt.currency_id = c.id
                    WHERE mt.session_id = %s
                """
                
                # 2. جلب الفحوصات (Audits) ودمجها في العرض
                query_audits = """
                    SELECT audit_time as date_time, 
                           'AUDIT' as type, 
                           difference as amount, 
                           'DZD' as currency, 
                           CONCAT('Trouvé: ', counted_amount, ' | Sys: ', expected_amount, ' | ', COALESCE(notes,'')) as description
                    FROM SessionAudits
                    WHERE session_id = %s
                """
                
                # دمج الاستعلامين (Union) لترتيب الأحداث زمنياً
                full_query = f"({query_trans}) UNION ({query_audits}) ORDER BY date_time DESC"
                
                cursor.execute(full_query, (session_id, session_id))
                rows = cursor.fetchall()
            
            self.table_details.setRowCount(0)
            for r, row in enumerate(rows):
                self.table_details.insertRow(r)
                
                # Time
                dt = row['date_time']
                self.table_details.setItem(r, 0, QTableWidgetItem(str(dt.strftime("%H:%M"))))
                
                # Type
                typ = row['type']
                t_item = QTableWidgetItem(typ)
                if typ == 'AUDIT':
                    t_item.setForeground(QColor("#e67e22")) # برتقالي للفحص
                    t_item.setFont(QFont("Segoe UI", 9, QFont.Bold))
                elif typ == 'SALE':
                    t_item.setForeground(QColor("green"))
                elif typ == 'EXPENSE':
                    t_item.setForeground(QColor("red"))
                self.table_details.setItem(r, 1, t_item)
                
                # Amount / Diff
                amt = float(row['amount'])
                amt_item = QTableWidgetItem(f"{amt:,.2f}")
                
                # إذا كان فحصاً وكان الفرق سالباً (عجز)
                if typ == 'AUDIT' and amt < 0:
                     amt_item.setForeground(QColor("red"))
                     amt_item.setBackground(QColor("#fadbd8"))
                
                self.table_details.setItem(r, 2, amt_item)
                self.table_details.setItem(r, 3, QTableWidgetItem(row['currency']))
                self.table_details.setItem(r, 4, QTableWidgetItem(row['description']))
                
        except Exception as e:
            print(f"Error loading details: {e}")

# ============================================================
# TAB 2: [NEW] سجل المبيعات التفصيلي
# ============================================================
class SalesHistoryTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        # 1. Filters
        filter_layout = QHBoxLayout()
        
        filter_layout.addWidget(QLabel("Du:"))
        self.date_from = QDateEdit(QDate.currentDate().addDays(-30))
        self.date_from.setCalendarPopup(True)
        filter_layout.addWidget(self.date_from)
        
        filter_layout.addWidget(QLabel("Au:"))
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        filter_layout.addWidget(self.date_to)
        
        btn_search = QPushButton("Rechercher")
        btn_search.setIcon(qta.icon("fa5s.search", color="white"))
        btn_search.setStyleSheet("background-color: #3498db; color: white; padding: 5px 15px; border-radius: 4px; font-weight: bold;")
        btn_search.clicked.connect(self.load_sales)
        filter_layout.addWidget(btn_search)
        
        filter_layout.addStretch()
        layout.addLayout(filter_layout)

        # 2. Master-Detail View
        splitter = QSplitter(Qt.Vertical)
        
        # A. Master Table (Liste des Ventes)
        master_group = QGroupBox("Liste des Ventes (Factures)")
        master_layout = QVBoxLayout(master_group)
        
        self.table_sales = QTableWidget()
        cols_sales = ["ID Vente", "Date", "Client", "Total (DZD)", "Payé", "Reste", "État"]
        self.table_sales.setColumnCount(len(cols_sales))
        self.table_sales.setHorizontalHeaderLabels(cols_sales)
        self.table_sales.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_sales.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_sales.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_sales.setAlternatingRowColors(True)
        self.table_sales.itemSelectionChanged.connect(self.on_sale_selected)
        
        master_layout.addWidget(self.table_sales)
        splitter.addWidget(master_group)
        
        # B. Detail Table (Articles de la vente)
        detail_group = QGroupBox("Détails de la Vente Sélectionnée (Articles)")
        detail_layout = QVBoxLayout(detail_group)
        
        self.table_items = QTableWidget()
        cols_items = ["Code", "Article", "Poids (g)", "Prix Vente (U)", "Total Ligne"]
        self.table_items.setColumnCount(len(cols_items))
        self.table_items.setHorizontalHeaderLabels(cols_items)
        self.table_items.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_items.setEditTriggers(QAbstractItemView.NoEditTriggers)
        
        detail_layout.addWidget(self.table_items)
        splitter.addWidget(detail_group)
        
        layout.addWidget(splitter)

        # Load initially
        self.load_sales()

    def load_sales(self):
        d_from = self.date_from.date().toPython()
        d_to = self.date_to.date().toPython()
        
        query = """
            SELECT s.id, s.sale_date, c.name as client_name, 
                   s.final_amount, s.paid_amount, s.remaining_amount, s.payment_status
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
                
                # ID
                self.table_sales.setItem(r, 0, QTableWidgetItem(str(sale['id'])))
                # Date
                self.table_sales.setItem(r, 1, QTableWidgetItem(str(sale['sale_date'])))
                # Client
                self.table_sales.setItem(r, 2, QTableWidgetItem(sale['client_name'] or "Passager"))
                # Total
                self.table_sales.setItem(r, 3, QTableWidgetItem(f"{float(sale['final_amount']):,.2f}"))
                # Paid
                self.table_sales.setItem(r, 4, QTableWidgetItem(f"{float(sale['paid_amount']):,.2f}"))
                # Remaining
                rem = float(sale['remaining_amount'])
                rem_item = QTableWidgetItem(f"{rem:,.2f}")
                if rem > 0: rem_item.setForeground(QColor("red"))
                self.table_sales.setItem(r, 5, rem_item)
                
                # Status
                st = sale['payment_status']
                st_item = QTableWidgetItem(st)
                if st == 'Paid': st_item.setForeground(QColor("green"))
                elif st == 'Partial': st_item.setForeground(QColor("orange"))
                else: st_item.setForeground(QColor("red"))
                self.table_sales.setItem(r, 6, st_item)
                
                # Store ID for click event
                self.table_sales.item(r, 0).setData(Qt.UserRole, sale['id'])
                
            # Clear details
            self.table_items.setRowCount(0)
            
        except Exception as e:
            print(f"Erreur chargement ventes: {e}")

    def on_sale_selected(self):
        """عرض المنتجات عند اختيار فاتورة"""
        selected = self.table_sales.selectedItems()
        if not selected: return
        
        row = selected[0].row()
        sale_id = self.table_sales.item(row, 0).data(Qt.UserRole)
        
        self.load_sale_items(sale_id)

    def load_sale_items(self, sale_id):
        query = """
            SELECT si.*, i.name as product_name, i.barcode
            FROM SaleItems si
            JOIN Inventory i ON si.inventory_id = i.id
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
                
                self.table_items.setItem(r, 0, QTableWidgetItem(item['barcode']))
                self.table_items.setItem(r, 1, QTableWidgetItem(item['product_name']))
                self.table_items.setItem(r, 2, QTableWidgetItem(f"{float(item['sold_weight']):.2f}"))
                
                price = float(item['sold_price'])
                self.table_items.setItem(r, 3, QTableWidgetItem(f"{price:,.2f}"))
                
                # Total Ligne (approx if weight * price logic or fixed price)
                # Here assuming sold_price is total per item.
                self.table_items.setItem(r, 4, QTableWidgetItem(f"{price:,.2f}"))

        except Exception as e:
            print(f"Erreur détails vente: {e}")

# ============================================================
# TAB 3: سجل حركة المنتجات (من عدل ماذا) - [بقي كما هو]
# ============================================================
class ProductHistoryTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Filter
        filter_layout = QHBoxLayout()
        self.inp_search = QFrame() # Placeholder
        btn_refresh = QPushButton("Recharger l'historique produits")
        btn_refresh.clicked.connect(self.load_data)
        filter_layout.addWidget(btn_refresh)
        filter_layout.addStretch()
        layout.addLayout(filter_layout)
        
        # Table
        self.table = QTableWidget()
        cols = ["Date", "Utilisateur", "Action", "Produit", "Ancienne Val.", "Nouvelle Val.", "Notes"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        
        layout.addWidget(self.table)
        
        # Load initially
        self.load_data()
        
    def load_data(self):
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT ph.*, u.username, i.name as product_name
                    FROM ProductHistory ph
                    LEFT JOIN Users u ON ph.user_id = u.id
                    LEFT JOIN Inventory i ON ph.inventory_id = i.id
                    ORDER BY ph.action_date DESC LIMIT 100
                """
                cursor.execute(query)
                rows = cursor.fetchall()
            
            self.table.setRowCount(0)
            for r, row in enumerate(rows):
                self.table.insertRow(r)
                self.table.setItem(r, 0, QTableWidgetItem(str(row['action_date'])))
                self.table.setItem(r, 1, QTableWidgetItem(row['username'] or "Système"))
                self.table.setItem(r, 2, QTableWidgetItem(row['action_type']))
                self.table.setItem(r, 3, QTableWidgetItem(row['product_name'] or "Inconnu"))
                self.table.setItem(r, 4, QTableWidgetItem(str(row['old_value'])))
                self.table.setItem(r, 5, QTableWidgetItem(str(row['new_value'])))
                self.table.setItem(r, 6, QTableWidgetItem(row['notes']))
        except Exception as e:
            print(f"Erreur historique produits: {e}")


# ============================================================
# Main Class: الحاوية الرئيسية
# ============================================================
class GlobalHistoryView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        # Layout principal
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Title
        header = QFrame()
        header.setStyleSheet("background-color: white; border-bottom: 1px solid #ddd;")
        header.setFixedHeight(50)
        h_lay = QHBoxLayout(header)
        lbl_title = QLabel("Historique & Traçabilité")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c3e50;")
        h_lay.addWidget(lbl_title)
        layout.addWidget(header)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #e0e0e0; background: white; }
            QTabBar::tab { background: #f1f2f6; padding: 10px 20px; border-top-left-radius: 5px; border-top-right-radius: 5px; margin-right: 2px; }
            QTabBar::tab:selected { background: white; border-top: 2px solid #2980b9; font-weight: bold; color: #2980b9; }
        """)
        
        # Tab 1: Sessions
        self.tab_sessions = SessionHistoryTab(manager)
        self.tabs.addTab(self.tab_sessions, qta.icon("fa5s.cash-register"), "Sessions & Caisse")
        
        # Tab 2: [NEW] Ventes
        self.tab_sales = SalesHistoryTab(manager)
        self.tabs.addTab(self.tab_sales, qta.icon("fa5s.shopping-cart"), "Historique des Ventes")
        
        # Tab 3: Produits
        self.tab_products = ProductHistoryTab(manager)
        self.tabs.addTab(self.tab_products, qta.icon("fa5s.box-open"), "Historique Produits")
        
        layout.addWidget(self.tabs)
        
    def search_product_history(self, text):
        """يمكن استدعاؤها من النافذة الرئيسية عند البحث"""
        self.tabs.setCurrentIndex(2)
        # يمكن إضافة منطق البحث هنا لاحقاً