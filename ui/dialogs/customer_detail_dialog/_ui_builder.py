# ui/widgets/finance/_ui_builder.py
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget,
    QHeaderView, QPushButton, QTreeWidget, QLabel, QComboBox,
    QFrame, QTabWidget, QScroller, QSplitter, QAbstractItemView, QMenu
)
from PySide6.QtCore import Qt
import qtawesome as qta

from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)


class UIBuilder:
    """مسؤول عن بناء كامل واجهة CustomerDetailDialog."""

    def __init__(self, dlg):
        # dlg هو CustomerDetailDialog نفسه — نحتفظ بمرجع له
        self.dlg = dlg

    # ──────────────────────────────────────────────
    #  نقطة الدخول الرئيسية
    # ──────────────────────────────────────────────

    def build(self):
        d = self.dlg
        from PySide6.QtWidgets import QVBoxLayout
        root = QVBoxLayout(d)
        root.setContentsMargins(16, 16, 16, 12)
        root.setSpacing(12)

        root.addWidget(self._build_header())
        root.addWidget(self._build_splitter(), stretch=1)

        sep_bot = QFrame()
        sep_bot.setFrameShape(QFrame.HLine)
        sep_bot.setStyleSheet("color:#dcdde1; margin-top:2px;")
        root.addWidget(sep_bot)

        btn_close = QPushButton("✖   Fermer")
        apply_touch_button_defaults(btn_close)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #2c3e50; color: white;
                font-size: 15px; font-weight: bold; border-radius: 8px;
            }
            QPushButton:hover   { background-color: #34495e; }
            QPushButton:pressed { background-color: #1a252f; }
        """)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(d.close)
        root.addWidget(btn_close)

    # ──────────────────────────────────────────────
    #  1. HEADER
    # ──────────────────────────────────────────────

    def _build_header(self):
        d = self.dlg

        header_card = QFrame()
        header_card.setObjectName("card")
        h_lay = QHBoxLayout(header_card)
        h_lay.setContentsMargins(20, 14, 20, 14)
        h_lay.setSpacing(16)

        lbl_icon = QLabel("👤")
        lbl_icon.setStyleSheet("font-size:38px;")
        lbl_icon.setFixedWidth(52)
        h_lay.addWidget(lbl_icon)

        info_col = QVBoxLayout()
        info_col.setSpacing(2)
        d.lbl_name = QLabel(d.customer.get('name', ''))
        d.lbl_name.setStyleSheet("font-size:21px;font-weight:900;color:#2c3e50;")
        d.lbl_phone = QLabel(f"📞  {d.customer.get('phone', 'N/A')}")
        d.lbl_phone.setStyleSheet("font-size:13px;color:#7f8c8d;")
        info_col.addWidget(d.lbl_name)
        info_col.addWidget(d.lbl_phone)
        h_lay.addLayout(info_col)

        h_lay.addStretch()

        d.lbl_balance = QLabel()
        d.lbl_balance.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        h_lay.addWidget(d.lbl_balance)

        sep_v = QFrame()
        sep_v.setFrameShape(QFrame.VLine)
        sep_v.setStyleSheet("color:#e0e0e0; margin:6px 10px;")
        h_lay.addWidget(sep_v)

        d.btn_deposit = QPushButton("  + Versement Libre")
        d.btn_deposit.setIcon(qta.icon("fa5s.hand-holding-usd", color="white"))
        apply_touch_button_defaults(d.btn_deposit, primary=True)
        d.btn_deposit.setMinimumWidth(170)
        d.btn_deposit.setStyleSheet(
            "background-color:#27ae60;color:white;font-weight:bold;"
            "font-size:13px;border-radius:8px;padding:0 10px;"
        )
        d.btn_deposit.setCursor(Qt.PointingHandCursor)
        d.btn_deposit.clicked.connect(lambda: d._open_transaction('DEPOSIT'))

        d.btn_withdraw = QPushButton("  - Retrait")
        d.btn_withdraw.setIcon(qta.icon("fa5s.money-bill-wave", color="white"))
        apply_touch_button_defaults(d.btn_withdraw, danger=True)
        d.btn_withdraw.setMinimumWidth(170)
        d.btn_withdraw.setStyleSheet(
            "background-color:#c0392b;color:white;font-weight:bold;"
            "font-size:13px;border-radius:8px;padding:0 10px;"
        )
        d.btn_withdraw.setCursor(Qt.PointingHandCursor)
        d.btn_withdraw.clicked.connect(lambda: d._open_transaction('WITHDRAWAL'))

        btns_col = QVBoxLayout()
        btns_col.setSpacing(5)
        btns_col.addWidget(d.btn_deposit)
        btns_col.addWidget(d.btn_withdraw)
        h_lay.addLayout(btns_col)

        return header_card

    # ──────────────────────────────────────────────
    #  2. SPLITTER (Left + Right)
    # ──────────────────────────────────────────────

    def _build_splitter(self):
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(10)
        splitter.setStyleSheet("""
            QSplitter::handle { background-color:#e0e4ea; border-radius:4px; }
            QSplitter::handle:hover { background-color:#3498db; }
        """)
        splitter.addWidget(self._build_left_card())
        splitter.addWidget(self._build_right_card())
        splitter.setSizes([400, 660])
        return splitter

    # ──────────────────────────────────────────────
    #  LEFT: Tabs
    # ──────────────────────────────────────────────

    def _build_left_card(self):
        d = self.dlg

        left_card = QFrame()
        left_card.setObjectName("card")
        left_l = QVBoxLayout(left_card)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.setSpacing(0)

        d.tabs = QTabWidget()
        d.tabs.setStyleSheet("""
            QTabWidget::pane {
                border: none; background-color: white;
                border-bottom-left-radius: 10px; border-bottom-right-radius: 10px;
            }
            QTabBar::tab {
                background-color:#f4f6f9; border:none;
                border-bottom:3px solid transparent;
                padding:11px 18px; font-weight:bold; font-size:13px;
                color:#7f8c8d; margin-right:2px;
            }
            QTabBar::tab:selected { background-color:white; border-bottom:3px solid #3498db; color:#2c3e50; }
            QTabBar::tab:hover:!selected { background-color:#eaecf0; color:#2c3e50; }
        """)

        self._build_tab_active()
        self._build_tab_ongoing()

        left_l.addWidget(d.tabs)
        return left_card

    def _build_tab_active(self):
        d = self.dlg
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        row = QHBoxLayout()
        lbl = QLabel("🟢  Solde libre disponible (versements libres)")
        lbl.setStyleSheet("font-size:13px;font-weight:bold;color:#27ae60;")
        row.addWidget(lbl)
        row.addStretch()

        d.btn_print_a4 = QPushButton("📄 A4/A5")
        apply_touch_button_defaults(d.btn_print_a4)
        d.btn_print_a4.setStyleSheet(
            "background-color:#8e44ad;color:white;font-weight:bold;"
            "border-radius:6px;padding:0 12px;font-size:12px;"
        )
        d.btn_print_a4.setCursor(Qt.PointingHandCursor)
        d.btn_print_a4.clicked.connect(d._print_global_versement)

        d.btn_print_ticket = QPushButton("🧾 Ticket")
        apply_touch_button_defaults(d.btn_print_ticket)
        d.btn_print_ticket.setStyleSheet(
            "background-color:#2c3e50;color:white;font-weight:bold;"
            "border-radius:6px;padding:0 12px;font-size:12px;"
        )
        d.btn_print_ticket.setCursor(Qt.PointingHandCursor)
        d.btn_print_ticket.clicked.connect(d._print_thermal_global)

        row.addWidget(d.btn_print_a4)
        row.addWidget(d.btn_print_ticket)
        lay.addLayout(row)

        d.tbl_active = QTableWidget(0, 6)
        apply_touch_table_defaults(d.tbl_active)
        d.tbl_active.setHorizontalHeaderLabels(
            ["Date / versement libre", "Initial", "Consommé", "Solde libre", "Poids", "Action"]
        )
        hdr = d.tbl_active.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        d.tbl_active.setAlternatingRowColors(True)
        d.tbl_active.setEditTriggers(QAbstractItemView.NoEditTriggers)
        d.tbl_active.setSelectionMode(QAbstractItemView.NoSelection)
        d.tbl_active.verticalHeader().setVisible(False)
        d.tbl_active.verticalHeader().setDefaultSectionSize(40)
        d.tbl_active.setShowGrid(False)
        d.tbl_active.setStyleSheet("""
            QTableWidget {
                font-size:13px; background-color:#fdfefe;
                border:1px solid #e8f8f0; border-radius:8px;
                alternate-background-color:#f0faf4;
            }
            QHeaderView::section {
                font-size:12px; font-weight:bold;
                background-color:#eafaf1; color:#27ae60;
                padding:6px 8px; border:none; border-bottom:2px solid #2ecc71;
            }
            QTableWidget::item { padding:4px 8px; }
        """)
        lay.addWidget(d.tbl_active)
        d.tabs.addTab(tab, "🟢 Solde libre")

    def _build_tab_ongoing(self):
        d = self.dlg
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        header_lay = QHBoxLayout()
        lbl = QLabel("📦  Versements sur produit (factures partielles)")
        lbl.setStyleSheet("font-size:13px;font-weight:bold;color:#d35400;")
        header_lay.addWidget(lbl)
        header_lay.addStretch()

        btn_all_pdf = QPushButton("📄 Tout Imprimer (PDF)")
        apply_touch_button_defaults(btn_all_pdf)
        btn_all_pdf.setStyleSheet(
            "background-color:#e67e22;color:white;font-weight:bold;"
            "border-radius:6px;padding:0 12px;font-size:12px;"
        )
        btn_all_pdf.setCursor(Qt.PointingHandCursor)
        btn_all_pdf.clicked.connect(lambda: d._print_all_ongoing_acomptes(is_thermal=False))

        btn_all_ticket = QPushButton("🧾 Tout (Ticket)")
        apply_touch_button_defaults(btn_all_ticket)
        btn_all_ticket.setStyleSheet(
            "background-color:#2c3e50;color:white;font-weight:bold;"
            "border-radius:6px;padding:0 12px;font-size:12px;"
        )
        btn_all_ticket.setCursor(Qt.PointingHandCursor)
        btn_all_ticket.clicked.connect(lambda: d._print_all_ongoing_acomptes(is_thermal=True))

        header_lay.addWidget(btn_all_pdf)
        header_lay.addWidget(btn_all_ticket)
        lay.addLayout(header_lay)

        # 🟢 تعديل عدد الأعمدة ليصبح 6 (لإضافة زر الحذف)
        d.tbl_ongoing = QTableWidget(0, 6)
        apply_touch_table_defaults(d.tbl_ongoing)
        d.tbl_ongoing.setHorizontalHeaderLabels(
            ["Date", "Produit", "Facture / VP", "Montant VP", "Poids", "Action"]
        )
        hdr = d.tbl_ongoing.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        d.tbl_ongoing.setAlternatingRowColors(True)
        d.tbl_ongoing.setEditTriggers(QAbstractItemView.NoEditTriggers)
        d.tbl_ongoing.setSelectionMode(QAbstractItemView.NoSelection)
        d.tbl_ongoing.verticalHeader().setVisible(False)
        d.tbl_ongoing.verticalHeader().setDefaultSectionSize(40)
        d.tbl_ongoing.setShowGrid(False)
        d.tbl_ongoing.setStyleSheet("""
            QTableWidget {
                font-size:13px; background-color:#fdfefe;
                border:1px solid #fdebd0; border-radius:8px;
                alternate-background-color:#fef9f0;
            }
            QHeaderView::section {
                font-size:12px; font-weight:bold;
                background-color:#fdf2e9; color:#d35400;
                padding:6px 8px; border:none; border-bottom:2px solid #e67e22;
            }
            QTableWidget::item { padding:4px 8px; }
        """)
        d.tbl_ongoing.setContextMenuPolicy(Qt.CustomContextMenu)
        d.tbl_ongoing.customContextMenuRequested.connect(self._show_ongoing_context_menu)

        lay.addWidget(d.tbl_ongoing)
        d.tabs.addTab(tab, "📦 Versements produit")

    # ──────────────────────────────────────────────
    #  RIGHT: History
    # ──────────────────────────────────────────────

    def _build_right_card(self):
        d = self.dlg

        right_card = QFrame()
        right_card.setObjectName("card")
        right_l = QVBoxLayout(right_card)
        right_l.setContentsMargins(16, 14, 16, 14)
        right_l.setSpacing(10)

        # --- السطر العلوي ---
        hist_top = QHBoxLayout()
        lbl_hist = QLabel("📋  Historique: factures, VL, VP et crédit")
        lbl_hist.setStyleSheet("font-size:15px;font-weight:bold;color:#2c3e50;")
        hist_top.addWidget(lbl_hist)
        hist_top.addStretch()

        lbl_f = QLabel("Filtrer :")
        lbl_f.setStyleSheet("font-size:13px;color:#7f8c8d;font-weight:bold;")

        d.combo_filter_history = QComboBox()
        d.combo_filter_history.setMinimumWidth(240)
        apply_touch_input_defaults(d.combo_filter_history)
        d.combo_filter_history.setStyleSheet("""
            QComboBox {
                font-size:13px; padding:4px 8px;
                border-radius:6px; border:1px solid #bdc3c7;
                background-color:white;
            }
            QComboBox::drop-down { border:none; width:22px; }
        """)
        d.combo_filter_history.addItem("🔍  Toutes les opérations", "ALL")
        d.combo_filter_history.currentIndexChanged.connect(d._apply_history_filter)

        hist_top.addWidget(lbl_f)
        hist_top.addWidget(d.combo_filter_history)
        right_l.addLayout(hist_top)

        sep_line = QFrame()
        sep_line.setFrameShape(QFrame.HLine)
        sep_line.setStyleSheet("color:#f0f2f5; margin:0;")
        right_l.addWidget(sep_line)

        # --- الشجرة ---
        d.tree_history = QTreeWidget()
        apply_touch_table_defaults(d.tree_history)
        d.tree_history.setHeaderLabels(
            ["Date / Groupe", "Type", "Montant", "Notes / Produit", "Action"]
        )
        hdr = d.tree_history.header()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        d.tree_history.setAlternatingRowColors(True)
        d.tree_history.setSelectionBehavior(QAbstractItemView.SelectRows)
        d.tree_history.setRootIsDecorated(True)
        d.tree_history.setStyleSheet("""
            QTreeWidget {
                font-size:13px; background-color:white;
                border:none; outline:none;
            }
            QTreeWidget::item {
                padding:5px 4px; border-bottom:1px solid #f4f6f9;
            }
            QTreeWidget::item:selected { background-color:#3498db; color:white; }
            QHeaderView::section {
                font-size:12px; font-weight:bold;
                background-color:#f8f9fa;
                padding:8px 6px; border:none; border-bottom:2px solid #dee2e6;
            }
        """)
        QScroller.grabGesture(d.tree_history.viewport(), QScroller.TouchGesture)
        d.tree_history.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        d.tree_history.setContextMenuPolicy(Qt.CustomContextMenu)
        d.tree_history.customContextMenuRequested.connect(self._show_history_context_menu)

        right_l.addWidget(d.tree_history)
        return right_card

    # ──────────────────────────────────────────────
    #  Context Menus
    # ──────────────────────────────────────────────

    def _show_history_context_menu(self, position):
        d = self.dlg
        item = d.tree_history.itemAt(position)
        if not item:
            return
        sale_id = item.data(0, Qt.UserRole)
        if not sale_id:
            return
        menu = self._make_context_menu(d.tree_history, "#3498db")
        action_details = menu.addAction("📦 Afficher les détails du produit (Code-barres)")
        action = menu.exec(d.tree_history.viewport().mapToGlobal(position))
        if action == action_details:
            d._show_product_details_dialog(sale_id)

    def _show_ongoing_context_menu(self, position):
        d = self.dlg
        item = d.tbl_ongoing.itemAt(position)
        if not item:
            return
        row = item.row()
        first_item = d.tbl_ongoing.item(row, 0)
        if not first_item:
            return
        sale_id = first_item.data(Qt.UserRole)
        if not sale_id:
            return
        menu = self._make_context_menu(d.tbl_ongoing, "#d35400")
        action_details = menu.addAction("📦 Afficher les détails du produit (Code-barres)")
        action = menu.exec(d.tbl_ongoing.viewport().mapToGlobal(position))
        if action == action_details:
            d._show_product_details_dialog(sale_id)

    @staticmethod
    def _make_context_menu(parent_widget, selected_color: str) -> QMenu:
        menu = QMenu(parent_widget)
        menu.setStyleSheet(f"""
            QMenu {{
                background-color:white; border:1px solid #dcdde1; border-radius:6px;
            }}
            QMenu::item {{
                padding:10px 25px; font-size:13px; font-weight:bold; color:#2c3e50;
            }}
            QMenu::item:selected {{ background-color:{selected_color}; color:white; }}
        """)
        return menu
