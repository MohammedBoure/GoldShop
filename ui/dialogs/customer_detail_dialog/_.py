# ui/widgets/finance/customer_detail_dialog.py
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QTreeWidget, QMessageBox, QLabel, QComboBox,
    QDialog, QAbstractItemView, QTreeWidgetItem, QFrame, QTabWidget,
    QScroller, QSplitter, QMenu
)
from PySide6.QtGui import QFont, QColor, QDesktopServices
from PySide6.QtCore import Qt, QSize, QUrl

import qtawesome as qta
import datetime

from ui.tools.print_functions import print_thermal_facture, print_thermal_bon_versement
from ui.tools.invoice_generator import ReceiptGenerator, generate_invoice_pdf

import os, json, re, datetime
import win32print
from utils import calculate_and_print

from .dialogs import PrintChoiceDialog, InvoiceItemsDialog, TransactionDialog


class CustomerDetailDialog(QDialog):
    """
    نافذة كاملة بحجم الشاشة — تخطيط أفقي (QSplitter):

    ┌──────────────────────────────────────────────────────────────┐
    │  Header: اسم | هاتف | رصيد | [+ Versement] [- Retrait]      │
    ├───────────────────────────┬──────────────────────────────────┤
    │  🟢 Versements Libres     │  📋 Historique (filtrable)       │
    │  📦 Acomptes Produits     │                                  │
    ├───────────────────────────┴──────────────────────────────────┤
    │                      [✖  Fermer]                             │
    └──────────────────────────────────────────────────────────────┘
    """

    def __init__(self, customer_data, manager, parent=None):
        super().__init__(parent)
        self.customer = customer_data
        self.manager = manager
        self.selected_customer_id = customer_data['id']
        self.current_available_versements = []

        self.setWindowTitle(f"👤  Détails — {customer_data.get('name', '')}")
        
        # --- Modifying the window size to take up the full screen ---
        # 1. Get the available screen geometry (excluding the taskbar)
        screen_geometry = self.screen().availableGeometry()
        
        # 2. Resize the dialog to match the screen size
        self.resize(screen_geometry.width(), screen_geometry.height())
        
        # 3. Set the window state to Maximized
        self.setWindowState(Qt.WindowMaximized)
        # -------------------------------------------------------------

        self.setStyleSheet("""
            QDialog { background-color: #f0f2f5; }
            QFrame#card {
                background-color: white;
                border-radius: 10px;
                border: 1px solid #dcdde1;
            }
        """)

        self._build_ui()
        self._load_all_data()

    # ─────────────────────────────────────────────
    #  UI BUILD
    # ─────────────────────────────────────────────

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 12)
        root.setSpacing(12)

        # ══════════════════════════════════════════
        #  1. HEADER CARD
        # ══════════════════════════════════════════
        header_card = QFrame()
        header_card.setObjectName("card")
        h_lay = QHBoxLayout(header_card)
        h_lay.setContentsMargins(20, 14, 20, 14)
        h_lay.setSpacing(16)

        # avatar
        lbl_icon = QLabel("👤")
        lbl_icon.setStyleSheet("font-size:38px;")
        lbl_icon.setFixedWidth(52)
        h_lay.addWidget(lbl_icon)

        # name + phone
        info_col = QVBoxLayout()
        info_col.setSpacing(2)
        self.lbl_name = QLabel(self.customer.get('name', ''))
        self.lbl_name.setStyleSheet("font-size:21px;font-weight:900;color:#2c3e50;")
        self.lbl_phone = QLabel(f"📞  {self.customer.get('phone', 'N/A')}")
        self.lbl_phone.setStyleSheet("font-size:13px;color:#7f8c8d;")
        info_col.addWidget(self.lbl_name)
        info_col.addWidget(self.lbl_phone)
        h_lay.addLayout(info_col)

        h_lay.addStretch()

        # balance
        self.lbl_balance = QLabel()
        self.lbl_balance.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        h_lay.addWidget(self.lbl_balance)

        # vertical separator
        sep_v = QFrame()
        sep_v.setFrameShape(QFrame.VLine)
        sep_v.setStyleSheet("color:#e0e0e0; margin:6px 10px;")
        h_lay.addWidget(sep_v)

        # action buttons (vertical stack inside header)
        self.btn_deposit = QPushButton("  + Versement Libre")
        self.btn_deposit.setIcon(qta.icon("fa5s.hand-holding-usd", color="white"))
        self.btn_deposit.setFixedHeight(42)
        self.btn_deposit.setMinimumWidth(170)
        self.btn_deposit.setStyleSheet(
            "background-color:#27ae60;color:white;font-weight:bold;"
            "font-size:13px;border-radius:8px;padding:0 10px;"
            "QPushButton:hover{background-color:#2ecc71;}"
        )
        self.btn_deposit.setCursor(Qt.PointingHandCursor)
        self.btn_deposit.clicked.connect(lambda: self._open_transaction('DEPOSIT'))

        self.btn_withdraw = QPushButton("  - Retrait")
        self.btn_withdraw.setIcon(qta.icon("fa5s.money-bill-wave", color="white"))
        self.btn_withdraw.setFixedHeight(42)
        self.btn_withdraw.setMinimumWidth(170)
        self.btn_withdraw.setStyleSheet(
            "background-color:#c0392b;color:white;font-weight:bold;"
            "font-size:13px;border-radius:8px;padding:0 10px;"
        )
        self.btn_withdraw.setCursor(Qt.PointingHandCursor)
        self.btn_withdraw.clicked.connect(lambda: self._open_transaction('WITHDRAWAL'))

        btns_col = QVBoxLayout()
        btns_col.setSpacing(5)
        btns_col.addWidget(self.btn_deposit)
        btns_col.addWidget(self.btn_withdraw)
        h_lay.addLayout(btns_col)

        root.addWidget(header_card)

        # ══════════════════════════════════════════
        #  2. HORIZONTAL SPLITTER
        # ══════════════════════════════════════════
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(10)
        splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #e0e4ea;
                border-radius: 4px;
            }
            QSplitter::handle:hover {
                background-color: #3498db;
            }
        """)

        # ──────────────────────────────────────────
        #  LEFT: Tabs (versements + acomptes)
        # ──────────────────────────────────────────
        left_card = QFrame()
        left_card.setObjectName("card")
        left_l = QVBoxLayout(left_card)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.setSpacing(0)

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane {
                border: none;
                background-color: white;
                border-bottom-left-radius: 10px;
                border-bottom-right-radius: 10px;
            }
            QTabBar::tab {
                background-color: #f4f6f9;
                border: none;
                border-bottom: 3px solid transparent;
                padding: 11px 18px;
                font-weight: bold;
                font-size: 13px;
                color: #7f8c8d;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: white;
                border-bottom: 3px solid #3498db;
                color: #2c3e50;
            }
            QTabBar::tab:hover:!selected {
                background-color: #eaecf0;
                color: #2c3e50;
            }
        """)
        self._build_tab_active()
        self._build_tab_ongoing()
        left_l.addWidget(self.tabs)
        splitter.addWidget(left_card)

        # ──────────────────────────────────────────
        #  RIGHT: History
        # ──────────────────────────────────────────
        right_card = QFrame()
        right_card.setObjectName("card")
        right_l = QVBoxLayout(right_card)
        right_l.setContentsMargins(16, 14, 16, 14)
        right_l.setSpacing(10)

        # history header row
        hist_top = QHBoxLayout()
        lbl_hist = QLabel("📋  Historique des Opérations")
        lbl_hist.setStyleSheet("font-size:15px;font-weight:bold;color:#2c3e50;")
        hist_top.addWidget(lbl_hist)
        hist_top.addStretch()

        lbl_f = QLabel("Filtrer :")
        lbl_f.setStyleSheet("font-size:13px;color:#7f8c8d;font-weight:bold;")
        self.combo_filter_history = QComboBox()
        self.combo_filter_history.setMinimumWidth(240)
        self.combo_filter_history.setFixedHeight(34)
        self.combo_filter_history.setStyleSheet("""
            QComboBox {
                font-size:13px; padding:4px 8px;
                border-radius:6px; border:1px solid #bdc3c7;
                background-color:white;
            }
            QComboBox::drop-down { border:none; width:22px; }
        """)
        self.combo_filter_history.addItem("🔍  Toutes les opérations", "ALL")
        self.combo_filter_history.currentIndexChanged.connect(self._apply_history_filter)

        hist_top.addWidget(lbl_f)
        hist_top.addWidget(self.combo_filter_history)
        right_l.addLayout(hist_top)

        sep_line = QFrame()
        sep_line.setFrameShape(QFrame.HLine)
        sep_line.setStyleSheet("color:#f0f2f5; margin:0;")
        right_l.addWidget(sep_line)

        # tree
        self.tree_history = QTreeWidget()
        self.tree_history.setHeaderLabels(
            ["Date / Groupe", "Type", "Montant", "Notes / Produit", "Action"]
        )
        hdr = self.tree_history.header()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.tree_history.setAlternatingRowColors(True)
        self.tree_history.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tree_history.setRootIsDecorated(True)
        self.tree_history.setStyleSheet("""
            QTreeWidget {
                font-size:13px;
                background-color:white;
                border:none;
                outline:none;
            }
            QTreeWidget::item {
                padding:5px 4px;
                border-bottom:1px solid #f4f6f9;
            }
            QTreeWidget::item:selected {
                background-color:#3498db;
                color:white;
            }
            QHeaderView::section {
                font-size:12px; font-weight:bold;
                background-color:#f8f9fa;
                padding:8px 6px; border:none;
                border-bottom:2px solid #dee2e6;
            }
        """)
        QScroller.grabGesture(self.tree_history.viewport(), QScroller.TouchGesture)
        self.tree_history.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        
        # 🟢 الأسطر الجديدة التي تم إضافتها لتفعيل القائمة بالزر الأيمن
        self.tree_history.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree_history.customContextMenuRequested.connect(self._show_history_context_menu)
        # ---------------------------------------------------------

        right_l.addWidget(self.tree_history)

        splitter.addWidget(right_card)

        # ratio: 38% left / 62% right
        splitter.setSizes([400, 660])
        root.addWidget(splitter, stretch=1)

        # ══════════════════════════════════════════
        #  3. CLOSE BUTTON
        # ══════════════════════════════════════════
        sep_bot = QFrame()
        sep_bot.setFrameShape(QFrame.HLine)
        sep_bot.setStyleSheet("color:#dcdde1; margin-top:2px;")
        root.addWidget(sep_bot)

        btn_close = QPushButton("✖   Fermer")
        btn_close.setFixedHeight(50)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #2c3e50;
                color: white;
                font-size: 15px;
                font-weight: bold;
                border-radius: 8px;
            }
            QPushButton:hover  { background-color: #34495e; }
            QPushButton:pressed { background-color: #1a252f; }
        """)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.close)
        root.addWidget(btn_close)

    def _show_history_context_menu(self, position):
        item = self.tree_history.itemAt(position)
        if not item:
            return

        # استخراج رقم الفاتورة الذي قمنا بتخزينه
        sale_id = item.data(0, Qt.UserRole)
        
        # إذا لم يكن هناك sale_id (مثل حالة الدفع الحر) لا نظهر القائمة
        if not sale_id:
            return 

        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { 
                background-color: white; 
                border: 1px solid #dcdde1; 
                border-radius: 6px; 
            }
            QMenu::item { 
                padding: 10px 25px; 
                font-size: 13px; 
                font-weight: bold;
                color: #2c3e50; 
            }
            QMenu::item:selected { 
                background-color: #3498db; 
                color: white; 
            }
        """)

        action_details = menu.addAction("📦 Afficher les détails du produit (Code-barres)")
        
        # إظهار القائمة في مكان ضغطة الماوس
        action = menu.exec(self.tree_history.viewport().mapToGlobal(position))

        if action == action_details:
            self._show_product_details_dialog(sale_id)


    def _show_product_details_dialog(self, sale_id):
        try:
            # جلب تفاصيل الفاتورة بما فيها المنتجات من قاعدة البيانات
            sd = self.manager.sales.get_sale_details(sale_id)
            if not sd:
                QMessageBox.information(self, "Info", "Détails de la facture introuvables.")
                return

            items = sd.get('items', [])
            if not items:
                QMessageBox.information(self, "Info", "Aucun produit trouvé dans cette opération.")
                return

            # تجهيز النص الذي سيُعرض
            details_text = f"Facture #{sale_id:05d}\n"
            details_text += "="*45 + "\n\n"

            for i in items:
                name = i.get('item_name') or i.get('name') or 'Article inconnu'
                barcode = i.get('barcode', 'Non défini')
                weight = float(i.get('sold_weight') or 0)
                price = float(i.get('sold_price') or 0)
                note = i.get('custom_note', '')

                details_text += f"🏷️ Produit : {name}\n"
                details_text += f"⏸️ Code-barres : {barcode}\n"
                details_text += f"⚖️ Poids : {weight:.3f} g\n"
                details_text += f"💰 Prix : {price:,.2f} DA\n"
                if note:
                    details_text += f"📝 Note : {note}\n"
                details_text += "-"*45 + "\n"

            # عرض التفاصيل في نافذة أنيقة
            msg = QMessageBox(self)
            msg.setWindowTitle(f"Détails — Vente #{sale_id:05d}")
            msg.setIcon(QMessageBox.Information)
            msg.setText(f"<b>{len(items)} Produit(s) trouvé(s) pour cette opération :</b>\n\nAppuyez sur 'Show Details' pour voir les codes-barres.")
            msg.setDetailedText(details_text)
            
            # تكبير النافذة قليلاً لتناسب النص
            msg.setStyleSheet("""
                QMessageBox { background-color: white; }
                QLabel { font-size: 13px; color: #2c3e50; min-width: 300px; }
                QTextEdit { font-family: Consolas, monospace; font-size: 13px; min-width: 400px; min-height: 200px; }
            """)
            msg.exec()

        except Exception as e:
            QMessageBox.warning(self, "Erreur", f"Erreur lors de la récupération des détails : {e}")

    # ─────────────────────────────────────────────
    #  TAB BUILDERS
    # ─────────────────────────────────────────────

    def _build_tab_active(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        row = QHBoxLayout()
        lbl = QLabel("🟢  Versements Libres Disponibles")
        lbl.setStyleSheet("font-size:13px;font-weight:bold;color:#27ae60;")
        row.addWidget(lbl)
        row.addStretch()

        self.btn_print_a4 = QPushButton("📄 A4/A5")
        self.btn_print_a4.setFixedHeight(32)
        self.btn_print_a4.setStyleSheet(
            "background-color:#8e44ad;color:white;font-weight:bold;"
            "border-radius:6px;padding:0 12px;font-size:12px;"
        )
        self.btn_print_a4.setCursor(Qt.PointingHandCursor)
        self.btn_print_a4.clicked.connect(self._print_global_versement)

        self.btn_print_ticket = QPushButton("🧾 Ticket")
        self.btn_print_ticket.setFixedHeight(32)
        self.btn_print_ticket.setStyleSheet(
            "background-color:#2c3e50;color:white;font-weight:bold;"
            "border-radius:6px;padding:0 12px;font-size:12px;"
        )
        self.btn_print_ticket.setCursor(Qt.PointingHandCursor)
        self.btn_print_ticket.clicked.connect(self._print_thermal_global)

        row.addWidget(self.btn_print_a4)
        row.addWidget(self.btn_print_ticket)
        lay.addLayout(row)

        self.tbl_active = QTableWidget(0, 4)
        self.tbl_active.setHorizontalHeaderLabels(
            ["Date / Produit", "Initial", "Consommé", "Disponible ✅"]
        )
        self.tbl_active.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_active.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tbl_active.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl_active.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_active.setAlternatingRowColors(True)
        self.tbl_active.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_active.setSelectionMode(QAbstractItemView.NoSelection)
        self.tbl_active.verticalHeader().setVisible(False)
        self.tbl_active.verticalHeader().setDefaultSectionSize(40)
        self.tbl_active.setShowGrid(False)
        self.tbl_active.setStyleSheet("""
            QTableWidget {
                font-size:13px; background-color:#fdfefe;
                border:1px solid #e8f8f0; border-radius:8px;
                alternate-background-color:#f0faf4;
            }
            QHeaderView::section {
                font-size:12px; font-weight:bold;
                background-color:#eafaf1; color:#27ae60;
                padding:6px 8px; border:none;
                border-bottom:2px solid #2ecc71;
            }
            QTableWidget::item { padding:4px 8px; }
        """)
        lay.addWidget(self.tbl_active)
        self.tabs.addTab(tab, "🟢 Versements Libres")

    def _print_all_ongoing_acomptes(self, is_thermal=False):
        """تجميع كل المنتجات المحجوزة وطباعتها مع تاريخ الدفع الكامل"""
        try:
            rows = self.manager.client_payments.get_ongoing_product_acomptes(self.selected_customer_id)
            if not rows:
                return QMessageBox.warning(self, "Attention", "Aucun acompte actif à imprimer.")

            items_to_print = []
            sale_ids = set()
            total_net = 0.0
            total_weight = 0.0
            total_paid_money = 0.0
            total_paid_weight = 0.0

            for r in rows:
                sid = r.get('sale_id')
                if sid: sale_ids.add(sid)
                
                amt = float(r.get('amount') or 0)
                w_paid = float(r.get('purchased_weight') or 0)
                w_total = float(r.get('sold_weight') or 0)
                price_brut = float(r.get('sold_price') or 0)
                
                total_net += price_brut 
                total_weight += w_total
                total_paid_money += amt
                total_paid_weight += w_paid

                items_to_print.append({
                    'name': r.get('product_name', 'Article'),
                    'item_type': 'WEIGHT' if w_total > 0 else 'QTY',
                    'cart_sold_weight': w_total,
                    'cart_line_total': price_brut,
                    'allocated_payment': amt,
                    'item_paid_weight': w_paid
                })

            # 🟢 جلب تاريخ الدفعات الفعلي لكل هذه السلع
            all_history = self.manager.client_payments.get_payments_by_client(self.selected_customer_id)
            relevant_versements = []
            for p in all_history:
                if p.get('sale_id') in sale_ids:
                    relevant_versements.append({
                        'payment_date': p['payment_date'],
                        'amount': p['amount'],
                        'weight': p.get('purchased_weight', 0)
                    })
            
            # ترتيب الدفعات من الأقدم للأحدث
            relevant_versements.sort(key=lambda x: x['payment_date'])

            cfg = self._config()
            data_package = {
                'customer_name': self.customer['name'],
                'sale_id': 0, 
                'total_price': total_net,
                'total_weight': total_weight,
                'versements': relevant_versements, # 🟢 تم الإصلاح: تمرير الدفعات الآن
                'items': items_to_print,
                'exact_paid_weight': total_paid_weight
            }

            if is_thermal:
                try:
                    pname = win32print.GetDefaultPrinter()
                    calculate_and_print(data_package, print_thermal_bon_versement, f"Global_Acomptes", pname, theme=cfg.get("thermal_config", {}).get("print_profile", "default"))
                except: pass
            else:
                invoice_dir = cfg.get("invoice_path", "./factures")
                safe = re.sub(r'[\\/*?:"<>|]', "", self.customer['name']).strip() or "Client"
                client_dir = os.path.join(invoice_dir, safe)
                os.makedirs(client_dir, exist_ok=True)
                pdf_path = os.path.abspath(os.path.join(client_dir, f"Etat_Global_Acomptes.pdf"))
                
                final = ReceiptGenerator.generate_product_versement_receipt(data_package, pdf_path)
                QDesktopServices.openUrl(QUrl.fromLocalFile(final))

        except Exception as e:
            print(f"Error: {e}")

    def _build_tab_ongoing(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        # 🟢 إضافة سطر علوي للأزرار الشاملة
        header_lay = QHBoxLayout()
        lbl = QLabel("📦  Acomptes sur Produits (Factures Non Clôturées)")
        lbl.setStyleSheet("font-size:13px;font-weight:bold;color:#d35400;")
        header_lay.addWidget(lbl)
        header_lay.addStretch()

        btn_print_all_pdf = QPushButton("📄 Tout Imprimer (PDF)")
        btn_print_all_pdf.setFixedHeight(32)
        btn_print_all_pdf.setStyleSheet(
            "background-color:#e67e22;color:white;font-weight:bold;border-radius:6px;padding:0 12px;font-size:12px;"
        )
        btn_print_all_pdf.setCursor(Qt.PointingHandCursor)
        btn_print_all_pdf.clicked.connect(lambda: self._print_all_ongoing_acomptes(is_thermal=False))

        btn_print_all_ticket = QPushButton("🧾 Tout (Ticket)")
        btn_print_all_ticket.setFixedHeight(32)
        btn_print_all_ticket.setStyleSheet(
            "background-color:#2c3e50;color:white;font-weight:bold;border-radius:6px;padding:0 12px;font-size:12px;"
        )
        btn_print_all_ticket.setCursor(Qt.PointingHandCursor)
        btn_print_all_ticket.clicked.connect(lambda: self._print_all_ongoing_acomptes(is_thermal=True))

        header_lay.addWidget(btn_print_all_pdf)
        header_lay.addWidget(btn_print_all_ticket)
        lay.addLayout(header_lay)

        self.tbl_ongoing = QTableWidget(0, 5)
        self.tbl_ongoing.setHorizontalHeaderLabels(
            ["Date", "Produit", "Facture", "Montant", "Poids"]
        )
        self.tbl_ongoing.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tbl_ongoing.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tbl_ongoing.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tbl_ongoing.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tbl_ongoing.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        
        self.tbl_ongoing.setAlternatingRowColors(True)
        self.tbl_ongoing.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_ongoing.setSelectionMode(QAbstractItemView.NoSelection)
        self.tbl_ongoing.verticalHeader().setVisible(False)
        self.tbl_ongoing.verticalHeader().setDefaultSectionSize(40)
        self.tbl_ongoing.setShowGrid(False)
        self.tbl_ongoing.setStyleSheet("""
            QTableWidget {
                font-size:13px; background-color:#fdfefe;
                border:1px solid #fdebd0; border-radius:8px;
                alternate-background-color:#fef9f0;
            }
            QHeaderView::section {
                font-size:12px; font-weight:bold;
                background-color:#fdf2e9; color:#d35400;
                padding:6px 8px; border:none;
                border-bottom:2px solid #e67e22;
            }
            QTableWidget::item { padding:4px 8px; }
        """)
        
        self.tbl_ongoing.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tbl_ongoing.customContextMenuRequested.connect(self._show_ongoing_context_menu)

        lay.addWidget(self.tbl_ongoing)
        self.tabs.addTab(tab, "📦 Acomptes Produits")
    def _show_ongoing_context_menu(self, position):
        item = self.tbl_ongoing.itemAt(position)
        if not item:
            return

        # جلب الصف الذي تم الضغط عليه، ثم جلب الخلية الأولى (العمود 0) التي خزنّا فيها الـ sale_id
        row = item.row()
        first_item = self.tbl_ongoing.item(row, 0)
        
        if not first_item:
            return

        sale_id = first_item.data(Qt.UserRole)
        if not sale_id:
            return

        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { 
                background-color: white; 
                border: 1px solid #dcdde1; 
                border-radius: 6px; 
            }
            QMenu::item { 
                padding: 10px 25px; 
                font-size: 13px; 
                font-weight: bold;
                color: #2c3e50; 
            }
            QMenu::item:selected { 
                background-color: #d35400; /* استخدمنا البرتقالي ليتناسب مع ألوان قسم الأقساط */
                color: white; 
            }
        """)

        action_details = menu.addAction("📦 Afficher les détails du produit (Code-barres)")
        
        # إظهار القائمة
        action = menu.exec(self.tbl_ongoing.viewport().mapToGlobal(position))

        if action == action_details:
            # نستدعي نفس الدالة السابقة لعرض التفاصيل!
            self._show_product_details_dialog(sale_id)

    # ─────────────────────────────────────────────
    #  DATA LOADERS
    # ─────────────────────────────────────────────

    def _apply_history_filter(self, _index):
        self._load_history()

    def _load_all_data(self):
        self._load_active_versements()
        self._load_ongoing_acomptes()
        self._load_history()

    def _load_active_versements(self):
        self.tbl_active.setRowCount(0)
        total_available = 0.0
        try:
            self.current_available_versements = (
                self.manager.client_payments.get_available_deposits(self.selected_customer_id)
            )
            for idx, v in enumerate(self.current_available_versements):
                self.tbl_active.insertRow(idx)

                d = v['payment_date']
                date_str = d.strftime("%Y-%m-%d %H:%M") if isinstance(d, datetime.datetime) else str(d)
                p_name = v.get('product_name')
                if p_name:
                    date_str += f"\n({p_name})"

                amt  = float(v['amount'])
                used = float(v['used_amount'])
                rem  = float(v['remaining_amount'])
                total_available += rem

                self.tbl_active.setItem(idx, 0, QTableWidgetItem(date_str))

                i_amt = QTableWidgetItem(f"{amt:,.2f} DA")
                i_amt.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tbl_active.setItem(idx, 1, i_amt)

                i_used = QTableWidgetItem(f"{used:,.2f} DA")
                i_used.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                i_used.setForeground(QColor("#e74c3c") if used > 0 else QColor("#bdc3c7"))
                self.tbl_active.setItem(idx, 2, i_used)

                i_rem = QTableWidgetItem(f"{rem:,.2f} DA")
                i_rem.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                i_rem.setFont(QFont("", -1, QFont.Bold))
                i_rem.setForeground(QColor("#27ae60"))
                self.tbl_active.setItem(idx, 3, i_rem)

        except Exception as e:
            print(f"[CustomerDetailDialog] Error active versements: {e}")

        if total_available > 0:
            self.lbl_balance.setText(
                f"<div style='text-align:right;'>"
                f"<span style='font-size:11px;color:#7f8c8d;'>💰 TOTAL DISPONIBLE</span><br>"
                f"<span style='color:#27ae60;font-size:21px;font-weight:900;'>{total_available:,.2f} DA</span>"
                f"</div>"
            )
            self.btn_print_a4.setEnabled(True)
            self.btn_print_ticket.setEnabled(True)
        else:
            self.lbl_balance.setText(
                "<div style='text-align:right;font-size:13px;color:#bdc3c7;'>"
                "<i>Aucun solde disponible</i></div>"
            )
            self.btn_print_a4.setEnabled(False)
            self.btn_print_ticket.setEnabled(False)

    def _load_ongoing_acomptes(self):
        self.tbl_ongoing.setRowCount(0)
        try:
            rows = self.manager.client_payments.get_ongoing_product_acomptes(self.selected_customer_id)
            for idx, v in enumerate(rows):
                self.tbl_ongoing.insertRow(idx)

                sale_id = v.get('sale_id') or 0  
                product_name = v.get('product_name') or "Article inconnu"

                d = v['payment_date']
                date_str = d.strftime("%Y-%m-%d") if hasattr(d, 'strftime') else str(d).split()[0]
                item_date = QTableWidgetItem(date_str)
                item_date.setData(Qt.UserRole, sale_id)
                self.tbl_ongoing.setItem(idx, 0, item_date)

                self.tbl_ongoing.setItem(idx, 1, QTableWidgetItem(product_name))

                it = QTableWidgetItem(f"#{sale_id:05d}")
                it.setTextAlignment(Qt.AlignCenter)
                it.setForeground(QColor("#7f8c8d"))
                self.tbl_ongoing.setItem(idx, 2, it)

                amt = float(v.get('amount') or 0)
                it_a = QTableWidgetItem(f"{amt:,.2f} DA")
                it_a.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                it_a.setFont(QFont("", -1, QFont.Bold))
                it_a.setForeground(QColor("#d35400"))
                self.tbl_ongoing.setItem(idx, 3, it_a)

                w = float(v.get('purchased_weight') or 0)
                it_w = QTableWidgetItem(f"{w:.3f} g" if w > 0 else "—")
                it_w.setTextAlignment(Qt.AlignCenter)
                it_w.setFont(QFont("", -1, QFont.Bold))
                self.tbl_ongoing.setItem(idx, 4, it_w)

                # 🟢 إضافة أزرار الطباعة في العمود السادس
                btn_pdf = QPushButton("📄 PDF")
                btn_pdf.setStyleSheet(
                    "background-color:#3498db;color:white;border-radius:5px;"
                    "font-weight:bold;padding:4px 8px;font-size:12px;"
                )
                btn_pdf.setCursor(Qt.PointingHandCursor)
                btn_pdf.clicked.connect(
                    lambda _, s=sale_id, n=product_name: self._print_single({'sale_id': s, 'product_name': n}, is_thermal=False)
                )

                btn_ticket = QPushButton("🧾 Ticket")
                btn_ticket.setStyleSheet(
                    "background-color:#2c3e50;color:white;border-radius:5px;"
                    "font-weight:bold;padding:4px 8px;font-size:12px;"
                )
                btn_ticket.setCursor(Qt.PointingHandCursor)
                btn_ticket.clicked.connect(
                    lambda _, s=sale_id, n=product_name: self._print_single({'sale_id': s, 'product_name': n}, is_thermal=True)
                )

                action_widget = QWidget()
                action_layout = QHBoxLayout(action_widget)
                action_layout.setContentsMargins(3, 3, 3, 3)
                action_layout.setSpacing(5)
                action_layout.setAlignment(Qt.AlignCenter)
                action_layout.addWidget(btn_pdf)
                action_layout.addWidget(btn_ticket)

                self.tbl_ongoing.setCellWidget(idx, 5, action_widget)

        except Exception as e:
            print(f"[CustomerDetailDialog] Error ongoing acomptes: {e}")

    def _load_history(self):
        self.tree_history.clear()
        try:
            payments_history = self.manager.client_payments.get_payments_by_client(self.selected_customer_id)

            # — تحديث الفلتر —
            current_filter = self.combo_filter_history.currentData()
            self.combo_filter_history.blockSignals(True)
            self.combo_filter_history.clear()
            self.combo_filter_history.addItem("🔍  Toutes les opérations", "ALL")

            filter_options = {}
            for t in payments_history:
                s_id = t.get('sale_id')
                p_name = t.get('product_name')
                if s_id:
                    key = f"{s_id}_{p_name}" if p_name else str(s_id)
                    label = f"Vente #{s_id:05d} — {p_name or 'Articles Multiples'}"
                    if key not in filter_options:
                        filter_options[key] = label

            for key, label in filter_options.items():
                self.combo_filter_history.addItem(label, key)

            idx = self.combo_filter_history.findData(current_filter)
            self.combo_filter_history.setCurrentIndex(idx if idx >= 0 else 0)
            if idx < 0:
                current_filter = "ALL"
            self.combo_filter_history.blockSignals(False)

            # — فلترة —
            filtered_history = []
            for t in payments_history:
                s_id = t.get('sale_id')
                p_name = t.get('product_name')
                if current_filter != "ALL" and s_id:
                    key = f"{s_id}_{p_name}" if p_name else str(s_id)
                    if key != current_filter:
                        continue
                filtered_history.append(t)

            # — تجميع —
            grouped_data = {}
            free_payments = []

            for t in filtered_history:
                sale_id = t.get('sale_id')
                if sale_id:
                    p_name = t.get('product_name')
                    gk = f"{sale_id}_{p_name}" if p_name else str(sale_id)
                    if gk not in grouped_data:
                        grouped_data[gk] = {
                            'sale_id': sale_id,
                            'product_name': p_name or f"Facture #{sale_id}",
                            'total_amount': 0.0,
                            'payments': []
                        }
                    grouped_data[gk]['payments'].append(t)
                    grouped_data[gk]['total_amount'] += float(t['amount'])
                else:
                    free_payments.append(t)

            font_bold = QFont("", -1, QFont.Bold)

            # — عرض المجموعات —
            for gk, grp in grouped_data.items():
                sale_id = grp['sale_id']
                parent = QTreeWidgetItem(self.tree_history)
                
                # 🟢 تخزين رقم الفاتورة في السطر الأب للوصول إليه عند الضغط بالزر الأيمن
                parent.setData(0, Qt.UserRole, sale_id)
                
                parent.setSizeHint(0, QSize(0, 46))

                parent.setText(0, f"📁  Vente #{sale_id:05d} — {grp['product_name']}")
                parent.setFont(0, font_bold)
                parent.setForeground(0, QColor("#2c3e50"))
                for col in range(5):
                    parent.setBackground(col, QColor("#eef2f7"))

                parent.setText(1, "Facture")
                parent.setForeground(1, QColor("#95a5a6"))
                parent.setText(2, f"{grp['total_amount']:,.2f} DA")
                parent.setFont(2, font_bold)
                parent.setForeground(2, QColor("#2c3e50"))
                parent.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
                parent.setText(3, f"{len(grp['payments'])} opération(s)")
                parent.setForeground(3, QColor("#95a5a6"))

                btn_pdf = QPushButton("📄 A4/A5")
                btn_pdf.setStyleSheet(
                    "background-color:#3498db;color:white;border-radius:5px;"
                    "font-weight:bold;padding:4px 10px;font-size:12px;"
                )
                btn_pdf.setCursor(Qt.PointingHandCursor)
                btn_pdf.clicked.connect(
                    lambda _, s=sale_id, n=grp['product_name']:
                        self._print_single({'sale_id': s, 'product_name': n}, is_thermal=False)
                )

                btn_th = QPushButton("🧾 Ticket")
                btn_th.setStyleSheet(
                    "background-color:#2c3e50;color:white;border-radius:5px;"
                    "font-weight:bold;padding:4px 10px;font-size:12px;"
                )
                btn_th.setCursor(Qt.PointingHandCursor)
                btn_th.clicked.connect(
                    lambda _, s=sale_id, n=grp['product_name']:
                        self._print_single({'sale_id': s, 'product_name': n}, is_thermal=True)
                )

                aw = QWidget()
                al = QHBoxLayout(aw)
                al.setContentsMargins(3, 3, 3, 3)
                al.setSpacing(5)
                al.setAlignment(Qt.AlignCenter)
                al.addWidget(btn_pdf)
                al.addWidget(btn_th)
                self.tree_history.setItemWidget(parent, 4, aw)

                for t in grp['payments']:
                    child = QTreeWidgetItem(parent)
                    
                    # 🟢 تخزين رقم الفاتورة في السطر الابن للوصول إليه عند الضغط بالزر الأيمن
                    child.setData(0, Qt.UserRole, sale_id)
                    
                    child.setSizeHint(0, QSize(0, 40))

                    d = t['payment_date']
                    ds = d.strftime("%Y-%m-%d  %H:%M") if isinstance(d, datetime.datetime) else str(d)
                    child.setText(0, f"       ↳  {ds}")
                    child.setForeground(0, QColor("#555"))

                    ptype = t.get('payment_type', '')
                    if ptype == 'ACOMPTE_PRODUIT':
                        ty, clr = "Acompte", "#e67e22"
                    elif ptype == 'WALLET_USE':
                        ty, clr = "Solde Utilisé", "#8e44ad"
                    else:
                        ty, clr = "Paiement", "#2980b9"

                    child.setText(1, ty)
                    child.setForeground(1, QColor(clr))
                    if ptype == 'WALLET_USE':
                        child.setFont(1, font_bold)

                    child.setText(2, f"{float(t['amount']):,.2f} DA")
                    child.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
                    child.setForeground(2, QColor("#2c3e50"))
                    child.setText(3, t.get('notes', ''))
                    child.setForeground(3, QColor("#7f8c8d"))

                    btn_del = QPushButton("🗑️")
                    btn_del.setToolTip("Supprimer ce paiement")
                    btn_del.setStyleSheet(
                        "background-color:#e74c3c;color:white;border-radius:5px;"
                        "font-weight:bold;padding:3px 8px;font-size:12px;"
                    )
                    btn_del.setCursor(Qt.PointingHandCursor)
                    btn_del.clicked.connect(lambda _, p=t: self._delete_payment(p))

                    dw = QWidget()
                    dl = QHBoxLayout(dw)
                    dl.setContentsMargins(3, 3, 3, 3)
                    dl.setAlignment(Qt.AlignCenter)
                    dl.addWidget(btn_del)
                    self.tree_history.setItemWidget(child, 4, dw)

            # — versements libres —
            for t in free_payments:
                item = QTreeWidgetItem(self.tree_history)
                item.setSizeHint(0, QSize(0, 40))

                d = t['payment_date']
                ds = d.strftime("%Y-%m-%d  %H:%M") if isinstance(d, datetime.datetime) else str(d)
                item.setText(0, ds)

                ptype = t.get('payment_type', '')
                if ptype == 'WALLET_USE':
                    ty, clr = "Retrait / Utilisé", "#c0392b"
                else:
                    ty, clr = "Versement Libre", "#27ae60"

                item.setText(1, ty)
                item.setForeground(1, QColor(clr))
                item.setFont(1, font_bold)
                item.setText(2, f"{float(t['amount']):,.2f} DA")
                item.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
                item.setFont(2, font_bold)
                item.setText(3, t.get('notes', ''))
                item.setForeground(3, QColor("#7f8c8d"))

                btn_del = QPushButton("🗑️")
                btn_del.setStyleSheet(
                    "background-color:#e74c3c;color:white;border-radius:5px;"
                    "font-weight:bold;padding:3px 8px;font-size:12px;"
                )
                btn_del.setCursor(Qt.PointingHandCursor)
                btn_del.clicked.connect(lambda _, p=t: self._delete_payment(p))

                dw = QWidget()
                dl = QHBoxLayout(dw)
                dl.setContentsMargins(3, 3, 3, 3)
                dl.setAlignment(Qt.AlignCenter)
                dl.addWidget(btn_del)
                self.tree_history.setItemWidget(item, 4, dw)

            #self.tree_history.expandAll()

        except Exception as e:
            print(f"[CustomerDetailDialog] Error loading history: {e}")

    # ─────────────────────────────────────────────
    #  ACTIONS
    # ─────────────────────────────────────────────

    def _open_transaction(self, action_type):
        locs, currs = [], []
        try:
            if hasattr(self.manager, 'treasury'):
                locs = self.manager.treasury.get_all_locations(only_active=True)
            if hasattr(self.manager, 'currencies'):
                currs = self.manager.currencies.get_all_currencies()
        except:
            pass

        avail = self.current_available_versements if action_type == 'WITHDRAWAL' else []
        dlg = TransactionDialog(action_type, locs, currs, available_deposits=avail, parent=self)
        if not dlg.exec():
            return

        data = dlg.get_data()
        if data['amount'] <= 0:
            return QMessageBox.warning(self, "Erreur", "Montant invalide ou aucune sélection.")

        is_dzd = data['currency_code'] == 'DZD'
        success = False

        if is_dzd and action_type == 'DEPOSIT':
            pid = self.manager.client_payments.add_payment(
                client_id=self.selected_customer_id,
                amount=data['amount'],
                payment_type='VERSEMENT_LIBRE',
                notes=data['notes']
            )
            success = bool(pid)
            if success and data['apply_caisse'] and data['location_id']:
                try:
                    self.manager.cash_box.add_transaction(
                        location_id=data['location_id'], currency_id=data['currency_id'],
                        amount=data['amount'], transaction_type='PAYMENT',
                        description=f"Versement Libre | {data['notes']}", related_payment_id=pid
                    )
                except:
                    pass

        elif is_dzd and action_type == 'WITHDRAWAL':
            if not data['selected_deposits']:
                return QMessageBox.warning(self, "Erreur", "Veuillez sélectionner au moins un versement.")
            
            for dep in data['selected_deposits']:
                amt_to_withdraw = float(dep['remaining_amount'])
                
                # 🟢 التصحيح الجذري: سحب المال فعلياً من محفظة الأمانات إذا كان الرصيد مجمعاً (-999999)
                if dep['id'] == -999999:
                    try:
                        with self.manager.db.get_db_connection() as conn:
                            cursor = conn.cursor()
                            cursor.execute("""
                                INSERT INTO ClientWalletTransactions 
                                (client_id, currency_id, transaction_type, amount, description, user_id, transaction_date)
                                VALUES (%s, 1, 'WITHDRAWAL', %s, %s, %s, NOW())
                            """, (self.selected_customer_id, amt_to_withdraw, f"Retrait manuel: {data['notes']}", 1))
                            conn.commit()
                    except Exception as e:
                        print(f"Erreur retrait: {e}")
                else:
                    self.manager.client_payments.consume_payment(dep['id'], amt_to_withdraw)
            
            pid = self.manager.client_payments.add_payment(
                client_id=self.selected_customer_id,
                amount=data['amount'],
                payment_type='WALLET_USE',
                notes=f"Restitution Dépôt: {data['notes']}"
            )
            if pid:
                self.manager.client_payments.consume_payment(pid, data['amount'])
            
            success = True
            if data['apply_caisse'] and data['location_id']:
                try:
                    self.manager.cash_box.add_transaction(
                        location_id=data['location_id'], currency_id=data['currency_id'],
                        amount=data['amount'], transaction_type='WITHDRAWAL',
                        description=f"Restitution Versement | {data['notes']}"
                    )
                except:
                    pass
        else:
            success = self.manager.customers.add_transaction(
                self.selected_customer_id, action_type,
                data['amount'], data['currency_id'], data['notes']
            )
            if success and data['apply_caisse'] and data['location_id']:
                try:
                    self.manager.cash_box.add_transaction(
                        location_id=data['location_id'], currency_id=data['currency_id'],
                        amount=data['amount'],
                        transaction_type='DEPOSIT' if action_type == 'DEPOSIT' else 'WITHDRAWAL',
                        description=f"Amanat | {data['notes']}"
                    )
                except:
                    pass

        if success:
            self._load_all_data()
            if action_type == 'DEPOSIT' and is_dzd:
                msg = QMessageBox(self)
                msg.setWindowTitle("Impression")
                msg.setText("Versement enregistré. Imprimer le reçu ?")
                btn_a4     = msg.addButton("📄 A4/A5",  QMessageBox.ActionRole)
                btn_ticket = msg.addButton("🧾 Ticket", QMessageBox.ActionRole)
                msg.addButton("❌ Non", QMessageBox.RejectRole)
                msg.exec()
                if msg.clickedButton() == btn_a4:
                    self._print_global_versement()
                elif msg.clickedButton() == btn_ticket:
                    self._print_thermal_global()

    def _delete_payment(self, payment_data):
        amount = float(payment_data.get('amount', 0))
        reply = QMessageBox.question(
            self, 'Confirmation',
            f"Supprimer ce paiement de {amount:,.2f} DA ?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            ok = self.manager.client_payments.delete_payment(payment_data.get('id'))
            if ok:
                QMessageBox.information(self, "Succès", "Paiement supprimé.")
                self._load_all_data()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible de supprimer ce paiement.")

    # ─────────────────────────────────────────────
    #  PRINT HELPERS
    # ─────────────────────────────────────────────

    def _config(self):
        cfg = {}
        if os.path.exists("config.json"):
            try:
                with open("config.json", 'r', encoding='utf-8') as f:
                    cfg = json.load(f)
            except:
                pass
        return cfg

    def _print_global_versement(self):
        if not self.current_available_versements:
            return QMessageBox.warning(self, "Attention", "Aucun versement actif à imprimer.")
        cfg = self._config()
        cust_name = self.customer['name']
        safe = re.sub(r'[\\/*?:"<>|]', "", cust_name).strip() or "Client_Inconnu"
        client_dir = os.path.join(cfg.get("invoice_path", "./factures"), safe)
        os.makedirs(client_dir, exist_ok=True)
        pdf_path = os.path.abspath(os.path.join(
            client_dir,
            f"{datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}_Bon_Versement_Global.pdf"
        ))
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            final = ReceiptGenerator.generate_global_versement_receipt(
                {'customer_name': cust_name, 'phone': self.customer.get('phone', ''),
                 'versements': self.current_available_versements},
                pdf_path
            )
            QDesktopServices.openUrl(QUrl.fromLocalFile(final))
        except Exception as e:
            QMessageBox.warning(self, "Erreur", str(e))

    def _print_thermal_global(self):
        if not self.current_available_versements:
            return QMessageBox.warning(self, "Attention", "Aucun versement actif à imprimer.")
        try:
            printer_name = win32print.GetDefaultPrinter()
        except:
            return QMessageBox.warning(self, "Erreur", "Aucune imprimante par défaut.")
        cfg = self._config()
        try:
            calculate_and_print(
                {'shopName': cfg.get("shop_name", "Mon Magasin"),
                 'customer_name': self.customer['name'],
                 'phone': self.customer.get('phone', ''),
                 'versements': self.current_available_versements,
                 'currency': 'DA'},
                print_thermal_bon_versement,
                f"Bon_Versement_{self.customer['name']}",
                printer_name,
                theme=cfg.get("thermal_config", {}).get("print_profile", "default")
            )
        except Exception as e:
            QMessageBox.warning(self, "Erreur", str(e))

    def _print_single(self, payment_data, is_thermal=False):
        sale_id = payment_data.get('sale_id')
        target_product_name = payment_data.get('product_name')
        
        if not sale_id:
            return QMessageBox.information(self, "Info", "Opération non liée à une facture.")

        cust_name = self.customer['name']
        all_p = self.manager.client_payments.get_payments_by_client(self.selected_customer_id)
        
        if target_product_name and target_product_name != f"Facture #{sale_id}":
            related = sorted(
                [p for p in all_p if p.get('sale_id') == sale_id and p.get('product_name') == target_product_name],
                key=lambda x: x['payment_date']
            )
        else:
            related = sorted(
                [p for p in all_p if p.get('sale_id') == sale_id],
                key=lambda x: x['payment_date']
            )
            
        total_paid = sum(float(p['amount']) for p in related)

        items, total_brut, net, avg_ppg, total_weight = [], 0.0, 0.0, 0.0, 0.0
        exact_paid_weight_from_db = 0.0  # 🟢 متغير جديد لحفظ الوزن المدفوع بدقة
        is_fully_paid = False
        
        try:
            sd = self.manager.sales.get_sale_details(sale_id)
            if sd:
                ob = float(sd.get('total_amount', 0))
                on = float(sd.get('final_amount', ob))
                
                raw_items = sd.get('items', [])
                target_items = []
                
                if target_product_name and target_product_name != f"Facture #{sale_id}":
                    for i in raw_items:
                        item_name = i.get('item_name') or i.get('name') or 'Article'
                        if item_name == target_product_name:
                            target_items.append(i)
                else:
                    target_items = raw_items
                
                if not target_items:
                    target_items = raw_items

                is_fully_paid = all(bool(i.get('is_delivered')) for i in target_items)
                
                for i in target_items:
                    w  = float(i.get('sold_weight') or 0)
                    op = float(i.get('sold_price')  or 0)
                    total_weight += w
                    
                    # 🟢 قراءة الوزن المدفوع مباشرة من قاعدة البيانات وتجميعه
                    exact_paid_weight_from_db += float(i.get('item_paid_weight') or 0)
                    
                    ratio = (op / ob) if ob > 0 else 1.0
                    item_net = on * ratio
                    
                    net += item_net
                    total_brut += op
                    
                    items.append({
                        'name': i.get('item_name') or i.get('name') or 'Article',
                        'category_invoice_name': i.get('category_invoice_name') or i.get('invoice_display_name') or '',
                        'metal_invoice_name': i.get('metal_invoice_name') or '',
                        'item_type': 'WEIGHT' if w > 0 else 'QTY',
                        'cart_sold_weight': w, 'cart_sold_qty': 1,
                        'cart_line_total': item_net,
                        'allocated_payment': float(i.get('item_paid_weight', 0)) * (item_net / w) if w > 0 else item_net,
                        'custom_note': i.get('custom_note', ''),
                        'barcode': i.get('barcode', '')
                    })
                    
                if total_weight > 0 and net > 0:
                    avg_ppg = net / total_weight
        except Exception as e:
            print(f"Error _print_single details fetch: {e}")

        # إذا كانت القطعة مدفوعة بالكامل، فالوزن المتبقي صفر والوزن المدفوع هو الوزن الكلي
        if is_fully_paid:
            exact_paid_weight_from_db = total_weight

        gh = {}
        for p in related:
            amt = float(p['amount'])
            pg  = float(p.get('purchased_weight') or 0) or (amt / avg_ppg if avg_ppg > 0 else 0)
            d   = p['payment_date']
            key = d.strftime("%Y-%m-%d %H:%M") if hasattr(d, 'strftime') else str(d)[:16]
            if key not in gh:
                gh[key] = {'payment_date': key, 'amount': 0.0, 'weight': 0.0}
            gh[key]['amount'] += amt
            gh[key]['weight'] += pg
        history_for_pdf = list(gh.values())

        remainder = max(0.0, net - total_paid)
        if is_fully_paid:
            remainder = 0.0 
            total_paid = net 

        dlg_choice = PrintChoiceDialog(is_fully_paid, self)
        if not dlg_choice.exec():
            return
            
        is_acompte    = dlg_choice.is_acompte
        show_hist     = dlg_choice.show_history
        user_discount = dlg_choice.show_discount
        final_history = history_for_pdf if show_hist else []

        if not items:
            items = [{'name': target_product_name or f"Produit #{sale_id}",
                      'item_type': 'QTY', 'cart_sold_qty': 1,
                      'cart_line_total': total_paid, 'allocated_payment': total_paid,
                      'custom_note': ''}]

        dlg_items = InvoiceItemsDialog({'id': sale_id, 'items': items}, self.manager, self)
        if dlg_items.exec():
            for i, mi in enumerate(dlg_items.get_modified_items()):
                items[i]['custom_note'] = mi.get('custom_note', '')
        else:
            return

        cfg        = self._config()
        shop_name  = cfg.get("shop_name",  "Mon Magasin")
        shop_phone = cfg.get("shop_phone", "")
        th_theme   = cfg.get("thermal_config", {}).get("print_profile", "default")

        try:
            if is_thermal:
                try:
                    pname = win32print.GetDefaultPrinter()
                except:
                    return QMessageBox.warning(self, "Erreur", "Aucune imprimante par défaut.")
                if is_acompte:
                    # 🟢 استخدام الوزن الدقيق من الداتابيز مباشرة للطباعة الحرارية
                    paid_w = exact_paid_weight_from_db
                    calculate_and_print(
                        {'shopName': shop_name, 'customer_name': cust_name, 'sale_id': sale_id,
                         'total_price': net or 0.0, 'total_weight': total_weight,
                         'versements': final_history, 'total_paid': total_paid,
                         'total_paid_weight': paid_w,
                         'remainder_weight': max(0.0, total_weight - paid_w),
                         'currency': 'DA', 'items': items},
                        print_thermal_bon_versement, f"Ticket_Versement_{sale_id}", pname, theme=th_theme
                    )
                else:
                    pw_eq = exact_paid_weight_from_db if not is_fully_paid else total_weight
                    calculate_and_print(
                        {'shopName': shop_name, 'shopPhone': shop_phone,
                         'date': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
                         'sale_id': sale_id, 'client_name': cust_name,
                         'is_fully_paid': is_fully_paid,
                         'show_discount': user_discount and (total_brut > net),
                         'total_brut': total_brut or total_paid,
                         'discount': total_brut - net if total_brut > net else 0.0,
                         'net': net or total_paid, 'paid': total_paid,
                         'remainder': remainder, 'total_weight': total_weight,
                         'paid_weight_equiv': pw_eq, 'payments_history': final_history,
                         'items': items},
                        print_thermal_facture, f"Facture_N{sale_id}", pname, theme=th_theme
                    )
            else:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                if is_acompte:
                    invoice_dir = cfg.get("invoice_path", "./factures")
                    safe        = re.sub(r'[\\/*?:"<>|]', "", cust_name).strip() or "Client_Inconnu"
                    client_dir  = os.path.join(invoice_dir, safe)
                    os.makedirs(client_dir, exist_ok=True)
                    ds          = datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
                    pdf_path    = os.path.abspath(
                        os.path.join(client_dir, f"{ds}_Acompte_Produit_N{sale_id:05d}.pdf")
                    )
                    final = ReceiptGenerator.generate_product_versement_receipt(
                        {'customer_name': cust_name, 'sale_id': sale_id,
                         'total_price': net or 0.0, 'total_weight': total_weight,
                         'versements': final_history, 'items': items,
                         'exact_paid_weight': exact_paid_weight_from_db}, # 🟢 تمرير الوزن الدقيق للـ PDF
                        pdf_path
                    )
                    QDesktopServices.openUrl(QUrl.fromLocalFile(final))
                else:
                    generate_invoice_pdf(
                        sale_id=sale_id, client_name=cust_name, items=items,
                        total_brut=total_brut or total_paid,
                        discount=total_brut - net if total_brut > net else 0.0,
                        net=net or total_paid, paid=total_paid, remainder=remainder,
                        show_discount=user_discount and (total_brut > net),
                        payments_history=final_history,
                        exact_paid_weight=exact_paid_weight_from_db # 🟢 تمرير الوزن الدقيق للـ PDF
                    )
        except Exception as e:
            QMessageBox.warning(self, "Erreur", f"Erreur d'impression : {e}")