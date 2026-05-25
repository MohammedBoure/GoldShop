# ui/widgets/history/session_history.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QSplitter, QDateEdit, 
    QComboBox, QGroupBox
)
from PySide6.QtCore import Qt, QDate, Signal
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime
from ui.deferred_loading import defer_initial_load

class SessionHistoryTab(QWidget):
    go_to_sale_signal = Signal(int)

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        # إطار الفلاتر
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
        filter_layout.addWidget(self.combo_user)

        btn_refresh = QPushButton(" Actualiser")
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="white"))
        btn_refresh.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold; padding: 6px 15px; border-radius: 5px;")
        btn_refresh.clicked.connect(self.load_sessions_list)
        filter_layout.addWidget(btn_refresh)
        
        filter_layout.addStretch()
        layout.addWidget(filter_frame)

        # مقسم الشاشة (الرئيسي - التفاصيل)
        splitter = QSplitter(Qt.Vertical)
        
        # 1. جدول الجلسات
        session_group = QGroupBox("1. Liste des Sessions")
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

        # 2. جدول التفاصيل (Timeline)
        details_group = QGroupBox("2. Historique Détaillé de la Session")
        details_layout = QVBoxLayout(details_group)
        
        self.table_details = QTableWidget()
        # 🟢 إزالة عمود Action من هنا
        cols_det = ["Date & Heure", "Type", "Montant / Écart", "Devise", "Description / Note"]
        self.table_details.setColumnCount(len(cols_det))
        self.table_details.setHorizontalHeaderLabels(cols_det)
        
        header = self.table_details.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Stretch)

        self.table_details.setAlternatingRowColors(True)
        self.table_details.setEditTriggers(QTableWidget.NoEditTriggers)
        
        details_layout.addWidget(self.table_details)
        splitter.addWidget(details_group)

        layout.addWidget(splitter)
        
        defer_initial_load(self, self.refresh_data)

    def refresh_data(self):
        self.combo_user.blockSignals(True)
        current_user = self.combo_user.currentData()
        self.combo_user.clear()
        self.combo_user.addItem("Tous", None)
        self._load_users()
        if current_user is not None:
            idx = self.combo_user.findData(current_user)
            if idx >= 0:
                self.combo_user.setCurrentIndex(idx)
        self.combo_user.blockSignals(False)
        self.load_sessions_list()

    def _load_users(self):
        try:
            users = self.manager.users.get_all_users()
            for u in users:
                self.combo_user.addItem(u['username'], u['id'])
        except: pass

    def load_sessions_list(self):
        d_from = self.date_from.date().toPython()
        d_to = self.date_to.date().toPython()
        user_id = self.combo_user.currentData()

        query = """
            SELECT 
                rs.id, rs.opened_at, rs.closed_at, rs.status,
                u.username, loc.name as loc_name,
                sr.expected_amount,
                sr.counted_amount,
                (sr.counted_amount - sr.expected_amount) as diff_val
            FROM RegisterSessions rs
            JOIN Users u ON rs.user_id = u.id
            JOIN TreasuryLocations loc ON rs.location_id = loc.id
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
            
            font_bold = QFont("Segoe UI", 9)
            font_bold.setBold(True)

            for row_idx, sess in enumerate(sessions):
                self.table_sessions.insertRow(row_idx)
                
                self.table_sessions.setItem(row_idx, 0, QTableWidgetItem(str(sess['id'])))
                self.table_sessions.setItem(row_idx, 1, QTableWidgetItem(sess['loc_name']))
                self.table_sessions.setItem(row_idx, 2, QTableWidgetItem(sess['username']))
                self.table_sessions.setItem(row_idx, 3, QTableWidgetItem(sess['opened_at'].strftime("%Y-%m-%d %H:%M")))
                close_str = sess['closed_at'].strftime("%Y-%m-%d %H:%M") if sess['closed_at'] else "-"
                self.table_sessions.setItem(row_idx, 4, QTableWidgetItem(close_str))
                
                db_status = sess['status']
                if db_status == 'OPEN':
                    display_status = "OUVERTE"
                elif db_status == 'CLOSED':
                    display_status = "FERMÉE"
                else:
                    display_status = db_status

                st_item = QTableWidgetItem(display_status)
                if db_status == 'OPEN':
                    st_item.setForeground(QColor("#27ae60"))
                    st_item.setFont(font_bold)
                self.table_sessions.setItem(row_idx, 5, st_item)
                
                if db_status == 'CLOSED':
                    th_val = float(sess['expected_amount'] or 0)
                    self.table_sessions.setItem(row_idx, 6, QTableWidgetItem(f"{th_val:,.2f}"))
                    
                    rl_val = float(sess['counted_amount'] or 0)
                    self.table_sessions.setItem(row_idx, 7, QTableWidgetItem(f"{rl_val:,.2f}"))
                    
                    diff_val = float(sess['diff_val'] or 0)
                    diff_item = QTableWidgetItem(f"{diff_val:+,.2f}")
                    diff_item.setFont(font_bold)
                    if diff_val < -0.01: 
                        diff_item.setForeground(QColor("#c0392b"))
                        diff_item.setBackground(QColor("#fadbd8"))
                    elif diff_val > 0.01:
                        diff_item.setForeground(QColor("blue"))
                        diff_item.setBackground(QColor("#d6eaf8"))
                    self.table_sessions.setItem(row_idx, 8, diff_item)
                else:
                    self.table_sessions.setItem(row_idx, 6, QTableWidgetItem("-"))
                    self.table_sessions.setItem(row_idx, 7, QTableWidgetItem("-"))
                    self.table_sessions.setItem(row_idx, 8, QTableWidgetItem("..."))

                self.table_sessions.item(row_idx, 0).setData(Qt.UserRole, sess['id'])

        except Exception as e:
            print(f"Error loading sessions: {e}")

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
                
                query_open = """
                    SELECT 
                        opened_at as date_time, 
                        'OUVERTURE' as type, 
                        opening_amount as amount, 
                        'DZD' as currency, 
                        COALESCE(opening_note, 'Ouverture standard') as description,
                        NULL as expected_val, NULL as counted_val,
                        NULL as related_sale_id
                    FROM RegisterSessions WHERE id = %s
                """

                query_close = """
                    SELECT 
                        closed_at as date_time, 
                        'CLÔTURE' as type, 
                        0 as amount, 
                        '-' as currency, 
                        COALESCE(closing_note, 'Fermeture standard sans note') as description,
                        NULL as expected_val, NULL as counted_val,
                        NULL as related_sale_id
                    FROM RegisterSessions WHERE id = %s AND closed_at IS NOT NULL
                """

                query_trans = """
                    SELECT 
                        mt.transaction_date as date_time, 
                        mt.transaction_type as type, 
                        mt.amount as amount, 
                        c.code as currency, 
                        mt.description as description,
                        NULL as expected_val, NULL as counted_val,
                        mt.related_sale_id as related_sale_id
                    FROM MoneyTransactions mt
                    JOIN Currencies c ON mt.currency_id = c.id
                    WHERE mt.session_id = %s
                """
                
                query_audits = """
                    SELECT 
                        a.audit_time as date_time, 
                        'AUDIT' as type, 
                        ad.difference as amount, 
                        c.code as currency, 
                        COALESCE(a.notes, '') as description,
                        ad.expected_amount as expected_val,
                        ad.counted_amount as counted_val,
                        NULL as related_sale_id
                    FROM SessionAudits a
                    JOIN SessionAuditDetails ad ON a.id = ad.audit_id
                    JOIN Currencies c ON ad.currency_id = c.id
                    WHERE a.session_id = %s AND (ad.expected_amount != 0 OR ad.counted_amount != 0) 
                """
                
                full_query = f"({query_open}) UNION ({query_close}) UNION ({query_trans}) UNION ({query_audits}) ORDER BY date_time DESC"
                
                cursor.execute(full_query, (session_id, session_id, session_id, session_id))
                rows = cursor.fetchall()
            
            self.table_details.setRowCount(0)
            
            font_bold = QFont("Segoe UI", 9)
            font_bold.setBold(True)

            for r, row in enumerate(rows):
                self.table_details.insertRow(r)
                
                dt = row['date_time']
                self.table_details.setItem(r, 0, QTableWidgetItem(dt.strftime("%Y-%m-%d %H:%M:%S")))
                
                typ = row['type']
                
                display_type = typ
                if typ == 'SALE': display_type = "VENTE"
                elif typ == 'PAYMENT': display_type = "PAIEMENT / ENTRÉE"
                elif typ == 'WITHDRAWAL': display_type = "RETRAIT / SORTIE"
                elif typ == 'DEPOSIT': display_type = "DÉPÔT / VERSEMENT"
                
                item_type = QTableWidgetItem(display_type)
                amount_val = float(row['amount'])
                
                if typ == 'CLÔTURE':
                    item_amount = QTableWidgetItem("-")
                else:
                    item_amount = QTableWidgetItem(f"{amount_val:+,.2f}")
                
                item_amount.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table_details.setItem(r, 3, QTableWidgetItem(row['currency']))
                
                item_desc = QTableWidgetItem(row['description'])
                bg_color = None

                if typ == 'OUVERTURE':
                    item_type.setText("🟢 OUVERTURE")
                    item_type.setForeground(QColor("#27ae60"))
                    item_type.setFont(font_bold)
                    item_amount.setForeground(QColor("#27ae60"))
                    item_amount.setFont(font_bold)
                    item_amount.setText(f"{amount_val:,.2f}")
                    bg_color = QColor("#e8f8f5")
                elif typ == 'CLÔTURE':
                    item_type.setText("🔴 CLÔTURE")
                    item_type.setForeground(QColor("#c0392b"))
                    item_type.setFont(font_bold)
                    bg_color = QColor("#fdedec")
                elif typ == 'AUDIT':
                    item_type.setText("🔍 AUDIT")
                    item_type.setForeground(QColor("#e67e22"))
                    item_type.setFont(font_bold)
                    expected = float(row['expected_val'] or 0)
                    counted = float(row['counted_val'] or 0)
                    rich_desc = f"✋ Physique: {counted:,.2f}  |  💻 Système: {expected:,.2f}"
                    if row['description']:
                        rich_desc += f"  (Note: {row['description']})"
                    item_desc.setText(rich_desc)
                    item_desc.setFont(font_bold)
                    bg_color = QColor("#fef9e7")
                    if amount_val < -0.01:
                        item_amount.setForeground(QColor("red"))
                        item_amount.setText(f"❌ {amount_val:,.2f}") 
                    elif amount_val > 0.01:
                        item_amount.setForeground(QColor("blue"))
                        item_amount.setText(f"⚠️ +{amount_val:,.2f}")
                    else:
                        item_amount.setForeground(QColor("green"))
                        item_amount.setText("✅ 0.00")
                else:
                    if amount_val < 0:
                        item_amount.setForeground(QColor("#c0392b"))
                    else:
                        item_amount.setForeground(QColor("#27ae60"))

                if bg_color:
                    for c in range(self.table_details.columnCount()):
                        if not self.table_details.item(r, c):
                            self.table_details.setItem(r, c, QTableWidgetItem(""))
                        self.table_details.item(r, c).setBackground(bg_color)

                self.table_details.setItem(r, 1, item_type)
                self.table_details.setItem(r, 2, item_amount)
                self.table_details.setItem(r, 4, item_desc)

        except Exception as e:
            print(f"Error loading details: {e}")
