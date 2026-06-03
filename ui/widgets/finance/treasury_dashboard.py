from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,QApplication,
    QScrollArea, QGridLayout, QPushButton, QSizePolicy, QSpacerItem,
    QDialog, QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor, QFont, QIcon
import qtawesome as qta
from ui.deferred_loading import defer_initial_load
from .transfer_dialog import TransferDialog

from .balance_details_dialog import BalanceDetailsDialog


class TreasuryCard(QFrame):
    def __init__(self, location_data, manager):
        super().__init__()
        self.manager = manager
        self.location_data = location_data
        
        # عرض البطاقة أصبح أكثر راحة
        self.setMinimumWidth(300)
        self.setMaximumWidth(450)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        
        is_safe = location_data['type'] == 'SAFE'
        
        bg_color = "white"
        border_color = "#e0e0e0"
        accent_color = "#2c3e50" if is_safe else "#16a085"
        icon_name = "fa5s.shield-alt" if is_safe else "fa5s.cash-register"
        type_label = "COFFRE FORT" if is_safe else "CAISSE"
        
        # استخدام اسم الكلاس لتفادي تعارض التصميم مع العناصر الداخلية
        self.setStyleSheet(f"""
            TreasuryCard {{
                background-color: {bg_color};
                border: 1px solid {border_color};
                border-radius: 8px;
            }}
            TreasuryCard:hover {{
                border: 1px solid {accent_color};
                background-color: #fcfcfc;
            }}
        """)
        
        from PySide6.QtWidgets import QGraphicsDropShadowEffect
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(10); shadow.setOffset(0, 3); shadow.setColor(QColor(0,0,0,20))
        self.setGraphicsEffect(shadow)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # --- الشريط العلوي ---
        header = QFrame()
        header.setStyleSheet(f"""
            QFrame {{
                background-color: {accent_color};
                border-top-left-radius: 8px; 
                border-top-right-radius: 8px;
                border-bottom-left-radius: 0px; 
                border-bottom-right-radius: 0px;
                border: none;
            }}
        """)
        header.setFixedHeight(45)
        
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(15, 0, 15, 0)
        
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon(icon_name, color="white").pixmap(18, 18))
        
        lbl_name = QLabel(location_data['name'])
        lbl_name.setStyleSheet("font-size: 15px; font-weight: bold; color: white; background: transparent; border: none;")
        
        lbl_type = QLabel(type_label)
        lbl_type.setStyleSheet("font-size: 10px; font-weight: bold; color: #ecf0f1; background: rgba(0,0,0,0.25); padding: 4px 6px; border-radius: 4px; border: none;")
        
        h_layout.addWidget(lbl_icon)
        h_layout.addWidget(lbl_name)
        h_layout.addStretch()
        h_layout.addWidget(lbl_type)
        
        layout.addWidget(header)
        
        # --- محتوى الأرصدة ---
        content = QWidget()
        content.setStyleSheet("background: transparent; border: none;")
        c_layout = QVBoxLayout(content)
        c_layout.setContentsMargins(15, 15, 15, 15)
        c_layout.setSpacing(10)
        
        has_balance = False
        balances = sorted(location_data['balances'], key=lambda x: x['code'] != 'DZD')
        
        for bal in balances:
            if bal['amount'] == 0 and bal['code'] != 'DZD':
                continue
            
            has_balance = True
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            
            curr_font = "bold" if bal['code'] == 'DZD' else "600"
            curr_color = "#2c3e50" if bal['code'] == 'DZD' else "#7f8c8d"
            
            lbl_code = QLabel(bal['code'])
            lbl_code.setStyleSheet(f"color: {curr_color}; font-weight: {curr_font}; font-size: 15px; border: none;")
            
            amt_val = bal['amount']
            amt_str = f"{amt_val:,.2f}"
            
            amt_color = "#27ae60"
            if amt_val < 0: amt_color = "#c0392b"
            elif amt_val == 0: amt_color = "#bdc3c7"
            
            lbl_amt = QLabel(amt_str)
            lbl_amt.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lbl_amt.setStyleSheet(f"color: {amt_color}; font-weight: bold; font-size: 17px; border: none;")
            
            row.addWidget(lbl_code)
            row.addStretch()
            row.addWidget(lbl_amt)
            
            # Details are available for any gram-based currency balance.
            if self._is_gram_balance(bal):
                curr_id = bal.get('currency_id') or bal.get('id')
                row.addSpacing(8)
                row.addWidget(self._build_details_button(location_data['id'], curr_id, bal['code']))
            
            c_layout.addLayout(row)
            
            # فاصل أنيق
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet("background-color: #f0f0f0; border: none;")
            c_layout.addWidget(line)

        if not has_balance:
            lbl_empty = QLabel("Aucun solde")
            lbl_empty.setAlignment(Qt.AlignCenter)
            lbl_empty.setStyleSheet("color: #bdc3c7; font-size: 12px; font-style: italic; margin-top: 10px; border: none;")
            c_layout.addWidget(lbl_empty)

        layout.addWidget(content)
        layout.addStretch()

    def _is_gram_balance(self, balance):
        symbol = str(balance.get('symbol') or '').strip().lower()
        code = str(balance.get('code') or '').strip().upper()
        return symbol == 'g' or code in {'OR', 'ARG', 'OC'}

    def _build_details_button(self, location_id, currency_id, currency_code):
        btn_details = QPushButton("Détails")
        btn_details.setObjectName("btn_gram_balance_details")
        btn_details.setIcon(qta.icon("fa5s.balance-scale", color="#1f6f8b"))
        btn_details.setIconSize(QSize(20, 20))
        btn_details.setCursor(Qt.PointingHandCursor)
        btn_details.setToolTip("Voir le stock physique et les lots titrés")
        btn_details.setStyleSheet("""
            QPushButton {
                background-color: #eef8fb;
                color: #1f6f8b;
                border: 1px solid #b9dce8;
                border-radius: 8px;
                padding: 0 10px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #d7eef5; border-color: #7fb8c9; }
            QPushButton:pressed { background-color: #c4e4ee; }
        """)
        btn_details.setMinimumSize(104, 48)
        btn_details.setMaximumHeight(52)
        btn_details.clicked.connect(
            lambda checked=False, l_id=location_id, c_id=currency_id, c_code=currency_code:
            self.show_balance_details(l_id, c_id, c_code)
        )
        return btn_details

    def show_balance_details(self, location_id, currency_id, currency_code):
        if not currency_id:
            return
        dialog = BalanceDetailsDialog(self.manager, location_id, currency_id, currency_code, self)
        dialog.exec()

class TreasuryDashboard(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        top_bar = QFrame()
        top_bar.setFixedHeight(70)
        top_bar.setStyleSheet("background-color: white; border-bottom: 1px solid #dcdde1;")
        
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(20, 10, 20, 10)
        
        titles = QVBoxLayout()
        lbl_main = QLabel("Trésorerie Globale")
        lbl_main.setStyleSheet("font-size: 20px; font-weight: 800; color: #2c3e50;")
        lbl_sub = QLabel("Vue d'ensemble des soldes par emplacement")
        lbl_sub.setStyleSheet("font-size: 12px; color: #7f8c8d;")
        titles.addWidget(lbl_main)
        titles.addWidget(lbl_sub)
        
        tb_layout.addLayout(titles)
        tb_layout.addStretch()
        
        btn_transfer = QPushButton("Nouveau Transfert")
        btn_transfer.setIcon(qta.icon("fa5s.exchange-alt", color="white"))
        btn_transfer.setCursor(Qt.PointingHandCursor)
        btn_transfer.setStyleSheet("""
            QPushButton {
                background-color: #3498db; color: white; border-radius: 6px; 
                padding: 8px 15px; font-weight: bold; font-size: 13px; border: none;
            }
            QPushButton:hover { background-color: #2980b9; }
        """)
        btn_transfer.clicked.connect(self.open_transfer_dialog)
        
        btn_refresh = QPushButton()
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#7f8c8d"))
        btn_refresh.setToolTip("Actualiser")
        btn_refresh.setCursor(Qt.PointingHandCursor)
        btn_refresh.setFixedSize(35, 35)
        btn_refresh.setStyleSheet("""
            QPushButton {
                background-color: #f1f2f6; border-radius: 17px; border: 1px solid #dcdde1;
            }
            QPushButton:hover { background-color: #dfe4ea; }
        """)
        btn_refresh.clicked.connect(self.load_data)
        
        tb_layout.addWidget(btn_transfer)
        tb_layout.addSpacing(10)
        tb_layout.addWidget(btn_refresh)
        
        layout.addWidget(top_bar)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background-color: #f8f9fa; border: none;")
        
        self.content_widget = QWidget()
        self.main_content_layout = QVBoxLayout(self.content_widget)
        self.main_content_layout.setContentsMargins(20, 20, 20, 20)
        self.main_content_layout.setSpacing(25)
        
        scroll.setWidget(self.content_widget)
        layout.addWidget(scroll)
        
        defer_initial_load(self, self.load_data)

    def load_data(self):
        while self.main_content_layout.count():
            item = self.main_content_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
            elif item.layout(): 
                while item.layout().count():
                    sub_item = item.layout().takeAt(0)
                    if sub_item.widget(): sub_item.widget().deleteLater()
        
        try:
            locations_data = self.manager.treasury.get_all_balances()
            
            safes = [l for l in locations_data if l['type'] == 'SAFE']
            registers = [l for l in locations_data if l['type'] == 'REGISTER']
            
            if safes:
                self.add_section_header("Coffres Forts & Réserves", "fa5s.shield-alt", "#2c3e50")
                self.add_cards_grid(safes)
                
            if safes and registers:
                spacer = QFrame()
                spacer.setFixedHeight(20)
                self.main_content_layout.addWidget(spacer)

            if registers:
                self.add_section_header("Points de Vente (Caisses)", "fa5s.cash-register", "#16a085")
                self.add_cards_grid(registers)
                
            self.main_content_layout.addStretch()

        except Exception as e:
            import logging
            logging.error(f"Error loading dashboard: {e}")

    def add_section_header(self, title, icon, color):
        container = QWidget()
        h_lay = QHBoxLayout(container)
        h_lay.setContentsMargins(5, 0, 0, 5)
        h_lay.setSpacing(10)
        
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon(icon, color=color).pixmap(24, 24))
        
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {color};")
        
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        line.setStyleSheet("color: #dcdde1;")
        
        h_lay.addWidget(lbl_icon)
        h_lay.addWidget(lbl_title)
        h_lay.addWidget(line)
        
        self.main_content_layout.addWidget(container)

    def add_cards_grid(self, locations):
        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setContentsMargins(0, 10, 0, 10)
        grid.setSpacing(15)
        grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        
        max_cols = 4 
        
        row, col = 0, 0
        for loc in locations:
            card = TreasuryCard(loc, self.manager)
            grid.addWidget(card, row, col)
            
            col += 1
            if col >= max_cols:
                col = 0
                row += 1
        
        self.main_content_layout.addWidget(grid_widget)
        
    def open_transfer_dialog(self):
        dlg = TransferDialog(self.manager, self)
        if dlg.exec():
            self.load_data()
