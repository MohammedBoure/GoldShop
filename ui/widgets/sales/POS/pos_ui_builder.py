from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QTableWidget, QHeaderView,
    QPushButton, QLineEdit, QGroupBox, QLabel, QFrame,
    QGridLayout, QWidget, QAbstractItemView, QSizePolicy, QCompleter
)
from PySide6.QtCore import Qt, QTimer, QStringListModel, QSize
from PySide6.QtGui import QFont
import qtawesome as qta
from PySide6.QtWidgets import QScroller

from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)


class POSUIBuilder:
    """
    Mixin — بناء كامل واجهة نقطة البيع (init_ui).
    يُستدعى مرة واحدة من __init__ عبر init_ui().
    """

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(15)

        # ---- Header ----
        header = QFrame()
        header.setStyleSheet(
            "background-color: #ecf0f1; border-radius: 8px; padding: 5px;"
        )
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(10, 10, 10, 10)

        lbl_caisse = QLabel(f"🖥️ Caisse: {self.session_info['location_name']}")
        lbl_caisse.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c3e50;")
        h_lay.addWidget(lbl_caisse)
        h_lay.addStretch()

        for text, color, slot in [
            (" 🔄 Actualiser",        "#3498db", self.refresh_data),
            (" + Nouvel Article",     "#27ae60", self.open_quick_add_product),
            (" Audit (Caisse)",       "#e67e22", self.perform_audit),
            (" Ventes & Versements",  "#8e44ad", self.open_daily_sales),
            (" Fermer Session",       "#c0392b", self.request_close),
        ]:
            btn = QPushButton(text)
            apply_touch_button_defaults(btn)
            btn.setStyleSheet(
                f"background-color: {color}; color: white; font-weight: bold; "
                f"border-radius: 6px; padding: 0 20px; font-size: 15px;"
            )
            btn.clicked.connect(slot)
            h_lay.addWidget(btn)
            h_lay.addSpacing(15)

        main_layout.addWidget(header)

        # ---- Input Row ----
        input_row = QHBoxLayout()

        # Client
        client_container = QWidget()
        client_vbox = QVBoxLayout(client_container)
        client_vbox.setContentsMargins(0, 0, 0, 0)
        client_vbox.setSpacing(5)

        # --- Client Header (العنوان + الرصيد الحر) ---
        client_header_lay = QHBoxLayout()
        client_header_lay.setContentsMargins(0, 0, 0, 0)
        
        lbl_client = QLabel("Client actuel:")
        lbl_client.setStyleSheet("font-size: 16px; font-weight: bold; color: #7f8c8d;")
        
        # إضافة Label جديد مخصص لعرض الرصيد الحر (Versement Libre)
        self.lbl_client_balance = QLabel("")
        self.lbl_client_balance.setStyleSheet("""
            background-color: #e8f8f5; border: 1px solid #2ecc71; color: #27ae60; 
            font-weight: bold; font-size: 14px; 
            border-radius: 4px; padding: 2px 8px;
        """)
        self.lbl_client_balance.hide() # إخفاء افتراضي حتى يتم تحديد زبون لديه رصيد
        
        client_header_lay.addWidget(lbl_client)
        client_header_lay.addWidget(self.lbl_client_balance)
        client_header_lay.addStretch()

        client_btns_layout = QHBoxLayout()

        self.btn_select_client = QPushButton("Client Passager")
        self.btn_select_client.setIcon(qta.icon("fa5s.user", color="#3498db"))
        self.btn_select_client.setIconSize(QSize(20, 20))
        self.btn_select_client.setFixedWidth(300)
        apply_touch_button_defaults(self.btn_select_client)
        self.btn_select_client.setStyleSheet("""
            QPushButton {
                font-size: 18px; font-weight: bold; color: #2c3e50;
                background-color: white; border: 2px solid #bdc3c7; border-radius: 8px;
                text-align: left; padding-left: 15px;
            }
            QPushButton:hover { border: 2px solid #3498db; background-color: #f1f8ff; }
        """)
        self.btn_select_client.setCursor(Qt.PointingHandCursor)
        self.btn_select_client.clicked.connect(self.open_client_selection_dialog)
        client_btns_layout.addWidget(self.btn_select_client)

        self.btn_add_versement = QPushButton(" + Versement Libre")
        self.btn_add_versement.setIcon(qta.icon("fa5s.wallet", color="white"))
        apply_touch_button_defaults(self.btn_add_versement)
        self.btn_add_versement.setStyleSheet("""
            QPushButton {
                font-size: 16px; font-weight: bold; color: white;
                background-color: #27ae60; border-radius: 8px; padding: 0 15px;
            }
            QPushButton:hover { background-color: #2ecc71; }
        """)
        self.btn_add_versement.setCursor(Qt.PointingHandCursor)
        self.btn_add_versement.setToolTip("Enregistrer une avance libre pour le client selectionne")
        self.btn_add_versement.clicked.connect(self.add_client_versement)
        client_btns_layout.addWidget(self.btn_add_versement)
        client_btns_layout.addStretch()

        # تعديل مقترح في pos_ui_builder.py
        self.btn_advanced_payment = QPushButton(" + Versement Produit")
        self.btn_advanced_payment.setIcon(qta.icon("fa5s.hand-holding-usd", color="white"))
        apply_touch_button_defaults(self.btn_advanced_payment)
        self.btn_advanced_payment.setStyleSheet("""
            QPushButton {
                font-size: 16px; font-weight: bold; color: white;
                background-color: #8e44ad; border-radius: 8px; padding: 0 15px;
            }
            QPushButton:hover { background-color: #9b59b6; }
        """)
        self.btn_advanced_payment.setToolTip("Enregistrer un versement lie a un produit du panier")
        self.btn_advanced_payment.clicked.connect(self.open_advanced_payment_dialog)
        client_btns_layout.addWidget(self.btn_advanced_payment)

        client_vbox.addLayout(client_header_lay) 
        client_vbox.addLayout(client_btns_layout)
        input_row.addWidget(client_container, alignment=Qt.AlignTop)
        input_row.addSpacing(20)

        # Barcode
        barcode_container = QWidget()
        barcode_vbox = QVBoxLayout(barcode_container)
        barcode_vbox.setContentsMargins(0, 0, 0, 0)
        barcode_vbox.setSpacing(5)

        lbl_barcode = QLabel("Recherche Article / Code-barres:")
        lbl_barcode.setStyleSheet("font-size: 16px; font-weight: bold; color: #7f8c8d;")
        barcode_vbox.addWidget(lbl_barcode)

        bar_row = QHBoxLayout()
        self.inp_barcode = QLineEdit()
        self.inp_barcode.installEventFilter(self)
        self.inp_barcode.setPlaceholderText("Scanner ou taper le nom...")
        apply_touch_input_defaults(self.inp_barcode)
        self.inp_barcode.setStyleSheet("""
            QLineEdit { font-size: 18px; font-weight: bold; border: 2px solid #3498db;
                        border-radius: 6px; padding: 0 15px; }
            QLineEdit:focus { background-color: #ebf5fb; border: 2px solid #2980b9; }
        """)

        self.product_completer = QCompleter([])
        self.product_completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.product_completer.setFilterMode(Qt.MatchContains)
        self.product_completer.setCompletionMode(QCompleter.PopupCompletion)
        popup = self.product_completer.popup()
        popup.setMinimumWidth(500)
        popup.setStyleSheet("""
            QListView { font-size: 18px; font-weight: bold; background-color: white;
                        border: 2px solid #3498db; border-radius: 6px; }
            QListView::item { padding: 12px; border-bottom: 1px solid #ecf0f1; }
            QListView::item:selected { background-color: #3498db; color: white; }
        """)
        self.inp_barcode.setCompleter(self.product_completer)
        self.inp_barcode.returnPressed.connect(self.on_barcode_entered)
        self.inp_barcode.textChanged.connect(self.on_text_changed_auto_add)
        self.product_completer.activated.connect(self.on_completer_activated)
        bar_row.addWidget(self.inp_barcode)

        btn_manual_code = QPushButton()
        btn_manual_code.setIcon(qta.icon("fa5s.keyboard", color="white"))
        btn_manual_code.setToolTip("Clavier / saisie manuelle du code")
        apply_touch_button_defaults(btn_manual_code)
        btn_manual_code.setFixedWidth(60)
        btn_manual_code.setStyleSheet("background-color: #34495e; border-radius: 6px;")
        btn_manual_code.clicked.connect(self.open_numpad_for_barcode)
        bar_row.addWidget(btn_manual_code)

        self.btn_weight_filter = QPushButton()
        self.btn_weight_filter.setIcon(qta.icon("fa5s.filter", color="white"))
        self.btn_weight_filter.setToolTip("Filtrer par poids")
        apply_touch_button_defaults(self.btn_weight_filter)
        self.btn_weight_filter.setFixedWidth(60)
        self.btn_weight_filter.setStyleSheet("background-color: #7f8c8d; border-radius: 6px;")
        self.btn_weight_filter.clicked.connect(self.open_weight_filter)
        bar_row.addWidget(self.btn_weight_filter)

        barcode_vbox.addLayout(bar_row)

        # --- زر التفريغ الكامل للسلة ---
        self.btn_clear_cart = QPushButton()
        self.btn_clear_cart.setIcon(qta.icon("fa5s.broom", color="white"))  # أيقونة المكنسة/التنظيف
        apply_touch_button_defaults(self.btn_clear_cart, danger=True)
        self.btn_clear_cart.setFixedWidth(60)
        self.btn_clear_cart.setCursor(Qt.PointingHandCursor)
        self.btn_clear_cart.setToolTip("Vider le panier (Tirer tout)")
        self.btn_clear_cart.setStyleSheet("background-color: #e74c3c; border-radius: 6px;") # لون أحمر
        self.btn_clear_cart.clicked.connect(self.clear_cart_with_confirmation)
        bar_row.addWidget(self.btn_clear_cart)
        # -------------------------------
        
        input_row.addWidget(barcode_container, alignment=Qt.AlignTop)
        main_layout.addLayout(input_row)



        # ---- Cart Table ----
        self.cart_table = QTableWidget(0, 6)
        apply_touch_table_defaults(self.cart_table)
        self.cart_table.setHorizontalHeaderLabels(
            ["Code", "Article", "Dispo.", "À Vendre", "Total", "Act."]
        )
        header = self.cart_table.horizontalHeader()
        for col, mode in [
            (0, QHeaderView.ResizeToContents),
            (1, QHeaderView.Stretch),
            (2, QHeaderView.ResizeToContents),
            (3, QHeaderView.ResizeToContents),
            (4, QHeaderView.ResizeToContents),
            (5, QHeaderView.Fixed),
        ]:
            header.setSectionResizeMode(col, mode)
        self.cart_table.setColumnWidth(5, 70)
        self.cart_table.verticalHeader().setDefaultSectionSize(65)
        self.cart_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.cart_table.setStyleSheet("""
            QTableWidget { font-size: 16px; background-color: white; }
            QHeaderView::section { font-size: 15px; font-weight: bold;
                                   background-color: #f8f9fa; padding: 10px; }
            QTableWidget::item { padding: 10px; }
        """)
        self.cart_table.setFocusPolicy(Qt.NoFocus)
        self.cart_table.setSelectionMode(QTableWidget.NoSelection)
        self.cart_table.setEditTriggers(QTableWidget.NoEditTriggers)
        QScroller.grabGesture(self.cart_table.viewport(), QScroller.TouchGesture)
        self.cart_table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        main_layout.addWidget(self.cart_table, stretch=1)

        # ---- Bottom (Totals + Checkout Buttons) ----
        bottom_layout = QHBoxLayout()
        bottom_layout.setContentsMargins(0, 5, 0, 0)
        bottom_layout.setSpacing(15)

        btns_frame = QFrame()
        btns_frame.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        btns_layout = QVBoxLayout(btns_frame)
        btns_layout.setContentsMargins(0, 0, 0, 0)
        btns_layout.setSpacing(10)

        btn_direct = QPushButton(" PAIEMENT RAPIDE (DZD)")
        self.btn_direct_checkout = btn_direct
        btn_direct.setIcon(qta.icon("fa5s.money-bill-wave", color="white"))
        apply_touch_button_defaults(btn_direct, primary=True)
        btn_direct.setStyleSheet(
            "background-color: #2980b9; color: white; font-weight: bold; "
            "border-radius: 8px; font-size: 15px;"
        )
        btn_direct.clicked.connect(self.quick_checkout_dzd)

        btn_multi = QPushButton(" PAIEMENT MULTI-DEVISES")
        self.btn_multi_checkout = btn_multi
        btn_multi.setIcon(qta.icon("fa5s.coins", color="white"))
        apply_touch_button_defaults(btn_multi, primary=True)
        btn_multi.setStyleSheet(
            "background-color: #27ae60; color: white; font-weight: bold; "
            "border-radius: 8px; font-size: 15px;"
        )
        btn_multi.clicked.connect(self.checkout)

        btns_layout.addWidget(btn_direct)
        btns_layout.addWidget(btn_multi)
        bottom_layout.addWidget(btns_frame)

        # Totals box
        totals_box = QGroupBox("Facturation")
        totals_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        totals_box.setStyleSheet("""
            QGroupBox { font-weight: bold; font-size: 15px; border: 2px solid #dcdde1;
                        border-radius: 8px; margin-top: 5px; padding-top: 5px; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px;
                               padding: 0 5px; top: -8px; }
        """)
        t_lay = QGridLayout(totals_box)
        t_lay.setContentsMargins(15, 15, 15, 10)
        t_lay.setVerticalSpacing(10)
        t_lay.setHorizontalSpacing(20)

        # عمود يسار
        self.lbl_total_weight         = QLabel("0.00 g")
        self.lbl_total_raw            = QLabel("0.00 DA")
        self.lbl_avg_price_per_gram   = QLabel("0.00 DA/g")
        self.lbl_total_weight.setStyleSheet(
            "font-size: 15px; font-weight: bold; color: #8e44ad;"
        )
        self.lbl_total_raw.setStyleSheet(
            "font-size: 16px; font-weight: bold; color: #34495e;"
        )
        self.lbl_avg_price_per_gram.setStyleSheet(
            "font-size: 14px; font-weight: bold; color: #16a085;"
        )
        t_lay.addWidget(QLabel("Poids Total:"),    0, 0)
        t_lay.addWidget(self.lbl_total_weight,     0, 1)
        t_lay.addWidget(QLabel("Total Brut:"),     1, 0)
        t_lay.addWidget(self.lbl_total_raw,        1, 1)
        t_lay.addWidget(QLabel("Moyenne (Prix/g):"), 2, 0)
        t_lay.addWidget(self.lbl_avg_price_per_gram, 2, 1)

        # عمود يمين — أزرار التعديل
        lbl_ajustements = QLabel("Ajustements:")
        lbl_ajustements.setStyleSheet(
            "font-size: 14px; font-weight: bold; color: #7f8c8d;"
        )
        edit_buttons_layout = QHBoxLayout()
        edit_buttons_layout.setSpacing(10)

        self.btn_discount_pct = QPushButton("Remise: 0.00 %")
        apply_touch_button_defaults(self.btn_discount_pct)
        self.btn_discount_pct.setCursor(Qt.PointingHandCursor)
        self.btn_discount_pct.setStyleSheet(
            "background-color: #fdf2e9; border: 1px solid #e67e22; border-radius: 6px; "
            "font-size: 14px; font-weight: bold; color: #e67e22;"
        )
        self.btn_discount_pct.clicked.connect(self.open_numpad_for_discount_pct)

        self.btn_price_per_gram = QPushButton("Prix/g: 0.00 DA")
        apply_touch_button_defaults(self.btn_price_per_gram)
        self.btn_price_per_gram.setCursor(Qt.PointingHandCursor)
        self.btn_price_per_gram.setStyleSheet(
            "background-color: #f5eef8; border: 1px solid #8e44ad; border-radius: 6px; "
            "font-size: 14px; font-weight: bold; color: #8e44ad;"
        )
        self.btn_price_per_gram.clicked.connect(self.open_numpad_for_price_per_gram)

        self.btn_discount_value = QPushButton("Final: 0.00 DA")
        apply_touch_button_defaults(self.btn_discount_value)
        self.btn_discount_value.setCursor(Qt.PointingHandCursor)
        self.btn_discount_value.setStyleSheet(
            "background-color: #ebf5fb; border: 1px solid #2980b9; border-radius: 6px; "
            "font-size: 14px; font-weight: bold; color: #2980b9;"
        )
        self.btn_discount_value.clicked.connect(self.open_numpad_for_final_price)

        edit_buttons_layout.addWidget(self.btn_discount_pct)
        edit_buttons_layout.addWidget(self.btn_price_per_gram)
        edit_buttons_layout.addWidget(self.btn_discount_value)

        net_container = QWidget()
        net_lay = QHBoxLayout(net_container)
        net_lay.setContentsMargins(0, 0, 0, 0)

        self.lbl_discount_amount_display = QLabel("(- 0.00 DA)")
        self.lbl_discount_amount_display.setStyleSheet(
            "font-size: 14px; font-weight: bold; color: #e74c3c;"
        )
        self.lbl_net_to_pay = QLabel("0.00 DA")
        self.lbl_net_to_pay.setStyleSheet(
            "font-size: 26px; font-weight: 900; color: #c0392b;"
        )
        self.lbl_net_to_pay.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        net_lay.addWidget(self.lbl_discount_amount_display)
        net_lay.addStretch()
        net_lay.addWidget(self.lbl_net_to_pay)

        t_lay.addWidget(lbl_ajustements,       0, 2)
        t_lay.addLayout(edit_buttons_layout,   0, 3)
        t_lay.addWidget(QLabel("NET À PAYER:"), 1, 2, 2, 1)
        t_lay.addWidget(net_container,          1, 3, 2, 1)

        bottom_layout.addWidget(totals_box, stretch=1)
        main_layout.addLayout(bottom_layout)

        self.inp_barcode.setFocus()
        QTimer.singleShot(0, self.load_inventory_cache)
