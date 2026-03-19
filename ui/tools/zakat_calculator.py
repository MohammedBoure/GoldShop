# ui/tools/zakat_calculator.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QPushButton, 
    QDoubleSpinBox, QGroupBox, QFormLayout, QMessageBox, 
    QTreeWidget, QTreeWidgetItem, QHeaderView, QTableWidget, QTableWidgetItem, 
    QAbstractItemView, QScrollArea, QWidget
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor
import qtawesome as qta


class DetailsDialog(QDialog):
    """Fenêtre contextuelle pour afficher les détails des créances/dettes"""
    def __init__(self, title, data_list, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(600, 400)
        self.setStyleSheet("QDialog { background-color: #f8f9fa; }")

        layout = QVBoxLayout(self)
        
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("font-size: 20px; font-weight: bold; color: #2c3e50; margin-bottom: 10px;")
        layout.addWidget(lbl_title)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["Nom / Description", "Type / Devise", "Montant / Quantité"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setStyleSheet("""
            QTableWidget { background-color: #ffffff; border: 1px solid #ced4da; border-radius: 6px; font-size: 14px; }
            QHeaderView::section { background-color: #e9ecef; font-weight: bold; color: #2c3e50; padding: 8px; border: none; border-bottom: 2px solid #dee2e6; }
        """)
        layout.addWidget(self.table)

        btn_close = QPushButton("Fermer")
        btn_close.setStyleSheet("""
            QPushButton { background-color: #6c757d; color: white; border-radius: 4px; padding: 8px 20px; font-weight: bold; font-size: 14px; }
            QPushButton:hover { background-color: #5a6268; }
        """)
        btn_close.clicked.connect(self.accept)
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(btn_close)
        layout.addLayout(btn_layout)

        self.populate_data(data_list)

    def populate_data(self, data_list):
        self.table.setRowCount(len(data_list))
        for row, data in enumerate(data_list):
            item_name = QTableWidgetItem(data['name'])
            item_type = QTableWidgetItem(data['type'])
            
            if data['type'] == 'DZD':
                val_str = f"{data['amount']:,.2f} DA"
                color = QColor("#27ae60")
            elif 'Argent' in data['type']:
                val_str = f"{data['amount']:,.3f} g"
                color = QColor("#7f8c8d")
            else:
                val_str = f"{data['amount']:,.3f} g"
                color = QColor("#d35400")
                
            item_amount = QTableWidgetItem(val_str)
            item_amount.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            item_amount.setForeground(color)
            item_amount.setFont(QFont("", -1, QFont.Bold))

            self.table.setItem(row, 0, item_name)
            self.table.setItem(row, 1, item_type)
            self.table.setItem(row, 2, item_amount)


class ZakatCalculatorDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Calculatrice Zakat (Or, Argent et Amanat)")
        self.resize(800, 900)  
        self.total_liquidity_dzd = 0.0
        
        self.init_ui()
        self.load_treasury_data()

    def init_ui(self):
        self.setStyleSheet("QDialog { background-color: #f8f9fa; }")
        
        # 1. إنشاء منطقة التمرير (ScrollArea) لتعمل على الشاشات الصغيرة
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")
        
        scroll_content = QWidget()
        scroll_content.setStyleSheet("background-color: transparent;")
        
        layout = QVBoxLayout(scroll_content)
        layout.setSpacing(20)
        layout.setContentsMargins(20, 20, 20, 20)

        # ==========================================
        # 1. En-tête : Prix de l'or, de l'argent et Nissab
        # ==========================================
        top_frame = QFrame()
        top_frame.setStyleSheet("""
            QFrame { background-color: #ffffff; border: 1px solid #dee2e6; border-radius: 10px; }
            QLabel { border: none; }
        """)
        
        top_layout = QVBoxLayout(top_frame)
        top_layout.setContentsMargins(20, 15, 20, 15)
        top_layout.setSpacing(15)
        
        title_lbl = QLabel("Calcul Zakat")
        title_lbl.setStyleSheet("font-size: 24px; font-weight: 900; color: #2c3e50;")
        title_lbl.setAlignment(Qt.AlignCenter)
        
        # حاوية أفقية تجمع سعري الذهب والفضة معاً لتفادي اختفائهما
        prices_layout = QHBoxLayout()
        prices_layout.setSpacing(20)

        self.spin_gold_price = QDoubleSpinBox()
        self.spin_gold_price.setRange(0, 10000000)
        self.spin_gold_price.setPrefix("Prix Or: ")
        self.spin_gold_price.setSuffix(" DA")
        self.spin_gold_price.setValue(12000.00)
        self.spin_gold_price.setStyleSheet("""
            QDoubleSpinBox { font-size: 16px; font-weight: bold; color: #d35400; padding: 10px; 
                             border: 2px solid #e0e6ed; border-radius: 6px; background-color: #fffaf0; }
        """)
        self.spin_gold_price.valueChanged.connect(self.calculate_totals)
        self.spin_gold_price.valueChanged.connect(self.load_treasury_data)

        self.spin_silver_price = QDoubleSpinBox()
        self.spin_silver_price.setRange(0, 10000000)
        self.spin_silver_price.setPrefix("Prix Argent: ")
        self.spin_silver_price.setSuffix(" DA")
        self.spin_silver_price.setValue(250.00)
        self.spin_silver_price.setStyleSheet("""
            QDoubleSpinBox { font-size: 16px; font-weight: bold; color: #7f8c8d; padding: 10px; 
                             border: 2px solid #e0e6ed; border-radius: 6px; background-color: #f2f4f5; }
        """)
        self.spin_silver_price.valueChanged.connect(self.calculate_totals)
        self.spin_silver_price.valueChanged.connect(self.load_treasury_data)

        prices_layout.addWidget(self.spin_gold_price)
        prices_layout.addWidget(self.spin_silver_price)

        self.lbl_nissab = QLabel("---")
        self.lbl_nissab.setStyleSheet("font-size: 18px; font-weight: bold; color: #7f8c8d;")
        self.lbl_nissab.setAlignment(Qt.AlignCenter)

        top_layout.addWidget(title_lbl)
        top_layout.addLayout(prices_layout)
        top_layout.addWidget(self.lbl_nissab)
        
        layout.addWidget(top_frame)

        # ==========================================
        # 2. Trésorerie (Liquidité, Or et Argent en Caisse)
        # ==========================================
        grp_treasury = QGroupBox("1. Trésorerie & Métaux en Caisse")
        grp_treasury.setStyleSheet("""
            QGroupBox { font-size: 16px; font-weight: bold; color: #2980b9; 
                        border: 1px solid #dee2e6; border-radius: 8px; margin-top: 15px; background-color: #ffffff;}
            QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px; }
        """)
        t_layout = QVBoxLayout(grp_treasury)
        t_layout.setContentsMargins(15, 25, 15, 15)

        self.tree = QTreeWidget()
        self.tree.setMinimumHeight(200) 
        self.tree.setHeaderLabels(["Emplacement / Devise", "Quantité / Montant", "Taux (Change/Prix)", "Valeur Globale (DZD)"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.setStyleSheet("""
            QTreeWidget { background-color: #ffffff; border: 1px solid #e0e6ed; border-radius: 6px; font-size: 14px; color: #2c3e50; }
            QHeaderView::section { background-color: #f1f3f5; font-weight: bold; color: #2c3e50; padding: 10px; border: none; border-bottom: 2px solid #dee2e6; border-right: 1px solid #dee2e6; }
            QTreeWidget::item { padding: 5px; }
        """)
        t_layout.addWidget(self.tree)

        hbox_total_cash = QHBoxLayout()
        btn_refresh = QPushButton(" Actualiser Trésorerie")
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        btn_refresh.setStyleSheet("""
            QPushButton { background-color: #f8f9fa; border: 1px solid #ced4da; padding: 8px 15px; border-radius: 6px; font-weight: bold; font-size: 13px;}
            QPushButton:hover { background-color: #e2e6ea; }
        """)
        btn_refresh.clicked.connect(self.load_treasury_data)
        
        self.lbl_total_cash = QLabel("Total Évalué: 0.00 DA")
        self.lbl_total_cash.setStyleSheet("font-size: 16px; font-weight: bold; color: #2980b9; border: none;")
        
        hbox_total_cash.addWidget(btn_refresh)
        hbox_total_cash.addStretch()
        hbox_total_cash.addWidget(self.lbl_total_cash)
        t_layout.addLayout(hbox_total_cash)

        layout.addWidget(grp_treasury)

        # ==========================================
        # 3. Actifs et Passifs (Séparés عمودياً)
        # ==========================================
        mid_layout = QVBoxLayout() 
        mid_layout.setSpacing(15)
        
        spin_style_dzd = "font-size: 14px; font-weight: bold; padding: 6px; color: #2c3e50; border: 1px solid #ced4da; border-radius: 4px; background-color: #f8f9fa;"
        spin_style_gold = "font-size: 14px; font-weight: bold; padding: 6px; color: #d35400; border: 1px solid #f39c12; border-radius: 4px; background-color: #fdfae6;"
        spin_style_silver = "font-size: 14px; font-weight: bold; padding: 6px; color: #7f8c8d; border: 1px solid #bdc3c7; border-radius: 4px; background-color: #f2f4f5;"
        btn_detail_style = "background-color: #e9ecef; border: 1px solid #ced4da; border-radius: 4px; font-weight: bold; padding: 5px 15px; color: #495057;"

        # --- A. Actifs (+) ---
        grp_assets = QGroupBox("2. Autres Actifs (+) (Stock & Créances)")
        grp_assets.setStyleSheet("""
            QGroupBox { font-size: 16px; font-weight: bold; color: #27ae60; 
                        border: 1px solid #dee2e6; border-radius: 8px; margin-top: 15px; background-color: #ffffff;}
            QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px; }
        """)
        f_assets = QFormLayout(grp_assets)
        f_assets.setVerticalSpacing(10)
        f_assets.setContentsMargins(15, 20, 15, 15)

        self.spin_stock_dzd = QDoubleSpinBox(); self.spin_stock_dzd.setRange(0, 10**11); self.spin_stock_dzd.setSuffix(" DA"); self.spin_stock_dzd.setStyleSheet(spin_style_dzd); self.spin_stock_dzd.valueChanged.connect(self.calculate_totals)
        
        self.spin_credits_dzd = QDoubleSpinBox(); self.spin_credits_dzd.setRange(0, 10**11); self.spin_credits_dzd.setSuffix(" DA"); self.spin_credits_dzd.setStyleSheet(spin_style_dzd); self.spin_credits_dzd.valueChanged.connect(self.calculate_totals)
        
        self.spin_credits_gold = QDoubleSpinBox(); self.spin_credits_gold.setRange(0, 1000000); self.spin_credits_gold.setDecimals(3); self.spin_credits_gold.setSuffix(" g"); self.spin_credits_gold.setStyleSheet(spin_style_gold); self.spin_credits_gold.valueChanged.connect(self.calculate_totals)
        self.lbl_credits_gold_val = QLabel("(0.00 DA)"); self.lbl_credits_gold_val.setStyleSheet("color: #7f8c8d; font-weight: bold; font-size: 12px;")

        self.spin_credits_silver = QDoubleSpinBox(); self.spin_credits_silver.setRange(0, 1000000); self.spin_credits_silver.setDecimals(3); self.spin_credits_silver.setSuffix(" g"); self.spin_credits_silver.setStyleSheet(spin_style_silver); self.spin_credits_silver.valueChanged.connect(self.calculate_totals)
        self.lbl_credits_silver_val = QLabel("(0.00 DA)"); self.lbl_credits_silver_val.setStyleSheet("color: #7f8c8d; font-weight: bold; font-size: 12px;")

        hbox_cred_dzd = QHBoxLayout(); hbox_cred_dzd.setContentsMargins(0,0,0,0)
        hbox_cred_dzd.addWidget(self.spin_credits_dzd)
        btn_det_cred_dzd = QPushButton("🔍"); btn_det_cred_dzd.setStyleSheet(btn_detail_style)
        btn_det_cred_dzd.clicked.connect(lambda: self.show_client_details(filter_currency='DZD', balance_type='CREANCE'))
        hbox_cred_dzd.addWidget(btn_det_cred_dzd)

        hbox_cred_gold = QHBoxLayout(); hbox_cred_gold.setContentsMargins(0,0,0,0)
        hbox_cred_gold.addWidget(self.spin_credits_gold); hbox_cred_gold.addWidget(self.lbl_credits_gold_val)
        btn_det_cred_gold = QPushButton("🔍"); btn_det_cred_gold.setStyleSheet(btn_detail_style)
        btn_det_cred_gold.clicked.connect(lambda: self.show_client_details(filter_currency='OR', balance_type='CREANCE'))
        hbox_cred_gold.addWidget(btn_det_cred_gold)

        hbox_cred_silver = QHBoxLayout(); hbox_cred_silver.setContentsMargins(0,0,0,0)
        hbox_cred_silver.addWidget(self.spin_credits_silver); hbox_cred_silver.addWidget(self.lbl_credits_silver_val)
        btn_det_cred_silver = QPushButton("🔍"); btn_det_cred_silver.setStyleSheet(btn_detail_style)
        btn_det_cred_silver.clicked.connect(lambda: self.show_client_details(filter_currency='ARG', balance_type='CREANCE'))
        hbox_cred_silver.addWidget(btn_det_cred_silver)

        btn_fetch_clients_actifs = QPushButton(" Importer Soldes Clients")
        btn_fetch_clients_actifs.setIcon(qta.icon("fa5s.download", color="#27ae60"))
        btn_fetch_clients_actifs.setStyleSheet("QPushButton { padding: 8px; font-weight: bold; font-size: 13px; background-color: #e8f8f5; border: 1px solid #a3e4d7; border-radius: 4px; color: #117a65; }")
        btn_fetch_clients_actifs.clicked.connect(self.auto_fetch_clients)

        f_assets.addRow("📦 Stock en Vitrine (DZD):", self.spin_stock_dzd)
        f_assets.addRow(QFrame(frameShape=QFrame.HLine))
        f_assets.addRow("👥 Créances (DZD):", hbox_cred_dzd)
        f_assets.addRow("🟡 Créances (Or g):", hbox_cred_gold)
        f_assets.addRow("🥈 Créances (Argent g):", hbox_cred_silver)
        f_assets.addRow("", btn_fetch_clients_actifs)

        # --- B. Passifs (-) ---
        grp_liabs = QGroupBox("3. Passifs (-) (Dettes & Amanat)")
        grp_liabs.setStyleSheet("""
            QGroupBox { font-size: 16px; font-weight: bold; color: #c0392b; 
                        border: 1px solid #dee2e6; border-radius: 8px; margin-top: 15px; background-color: #ffffff;}
            QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px; }
        """)
        f_liabs = QFormLayout(grp_liabs)
        f_liabs.setVerticalSpacing(8)
        f_liabs.setContentsMargins(15, 20, 15, 15)

        self.spin_debts_dzd = QDoubleSpinBox(); self.spin_debts_dzd.setRange(0, 10**11); self.spin_debts_dzd.setSuffix(" DA"); self.spin_debts_dzd.setStyleSheet(spin_style_dzd); self.spin_debts_dzd.valueChanged.connect(self.calculate_totals)
        
        self.spin_debts_gold = QDoubleSpinBox(); self.spin_debts_gold.setRange(0, 1000000); self.spin_debts_gold.setDecimals(3); self.spin_debts_gold.setSuffix(" g"); self.spin_debts_gold.setStyleSheet(spin_style_gold); self.spin_debts_gold.valueChanged.connect(self.calculate_totals)
        self.lbl_debts_gold_val = QLabel("(0.00 DA)"); self.lbl_debts_gold_val.setStyleSheet("color: #7f8c8d; font-weight: bold; font-size: 12px;")

        self.spin_debts_silver = QDoubleSpinBox(); self.spin_debts_silver.setRange(0, 1000000); self.spin_debts_silver.setDecimals(3); self.spin_debts_silver.setSuffix(" g"); self.spin_debts_silver.setStyleSheet(spin_style_silver); self.spin_debts_silver.valueChanged.connect(self.calculate_totals)
        self.lbl_debts_silver_val = QLabel("(0.00 DA)"); self.lbl_debts_silver_val.setStyleSheet("color: #7f8c8d; font-weight: bold; font-size: 12px;")

        self.spin_client_deposits_dzd = QDoubleSpinBox(); self.spin_client_deposits_dzd.setRange(0, 10**11); self.spin_client_deposits_dzd.setSuffix(" DA"); self.spin_client_deposits_dzd.setStyleSheet(spin_style_dzd); self.spin_client_deposits_dzd.valueChanged.connect(self.calculate_totals)
        
        self.spin_client_deposits_gold = QDoubleSpinBox(); self.spin_client_deposits_gold.setRange(0, 1000000); self.spin_client_deposits_gold.setDecimals(3); self.spin_client_deposits_gold.setSuffix(" g"); self.spin_client_deposits_gold.setStyleSheet(spin_style_gold); self.spin_client_deposits_gold.valueChanged.connect(self.calculate_totals)
        self.lbl_client_deposits_gold_val = QLabel("(0.00 DA)"); self.lbl_client_deposits_gold_val.setStyleSheet("color: #7f8c8d; font-weight: bold; font-size: 12px;")

        self.spin_client_deposits_silver = QDoubleSpinBox(); self.spin_client_deposits_silver.setRange(0, 1000000); self.spin_client_deposits_silver.setDecimals(3); self.spin_client_deposits_silver.setSuffix(" g"); self.spin_client_deposits_silver.setStyleSheet(spin_style_silver); self.spin_client_deposits_silver.valueChanged.connect(self.calculate_totals)
        self.lbl_client_deposits_silver_val = QLabel("(0.00 DA)"); self.lbl_client_deposits_silver_val.setStyleSheet("color: #7f8c8d; font-weight: bold; font-size: 12px;")

        hbox_debt_dzd = QHBoxLayout(); hbox_debt_dzd.setContentsMargins(0,0,0,0)
        hbox_debt_dzd.addWidget(self.spin_debts_dzd)
        btn_det_debt_dzd = QPushButton("🔍"); btn_det_debt_dzd.setStyleSheet(btn_detail_style)
        btn_det_debt_dzd.clicked.connect(lambda: self.show_supplier_details(filter_currency='DZD'))
        hbox_debt_dzd.addWidget(btn_det_debt_dzd)

        hbox_debt_gold = QHBoxLayout(); hbox_debt_gold.setContentsMargins(0,0,0,0)
        hbox_debt_gold.addWidget(self.spin_debts_gold); hbox_debt_gold.addWidget(self.lbl_debts_gold_val)
        btn_det_debt_gold = QPushButton("🔍"); btn_det_debt_gold.setStyleSheet(btn_detail_style)
        btn_det_debt_gold.clicked.connect(lambda: self.show_supplier_details(filter_currency='OR'))
        hbox_debt_gold.addWidget(btn_det_debt_gold)

        hbox_debt_silver = QHBoxLayout(); hbox_debt_silver.setContentsMargins(0,0,0,0)
        hbox_debt_silver.addWidget(self.spin_debts_silver); hbox_debt_silver.addWidget(self.lbl_debts_silver_val)
        btn_det_debt_silver = QPushButton("🔍"); btn_det_debt_silver.setStyleSheet(btn_detail_style)
        btn_det_debt_silver.clicked.connect(lambda: self.show_supplier_details(filter_currency='ARG'))
        hbox_debt_silver.addWidget(btn_det_debt_silver)

        btn_fetch_suppliers = QPushButton(" Importer Dettes Frs")
        btn_fetch_suppliers.setIcon(qta.icon("fa5s.download", color="#c0392b"))
        btn_fetch_suppliers.setStyleSheet("QPushButton { padding: 8px; font-weight: bold; font-size: 13px; background-color: #fdedec; border: 1px solid #f5b7b1; border-radius: 4px; color: #943126; }")
        btn_fetch_suppliers.clicked.connect(self.auto_fetch_suppliers)

        hbox_depot_dzd = QHBoxLayout(); hbox_depot_dzd.setContentsMargins(0,0,0,0)
        hbox_depot_dzd.addWidget(self.spin_client_deposits_dzd)
        btn_det_depot_dzd = QPushButton("🔍"); btn_det_depot_dzd.setStyleSheet(btn_detail_style)
        btn_det_depot_dzd.clicked.connect(lambda: self.show_client_details(filter_currency='DZD', balance_type='DEPOT'))
        hbox_depot_dzd.addWidget(btn_det_depot_dzd)

        hbox_depot_gold = QHBoxLayout(); hbox_depot_gold.setContentsMargins(0,0,0,0)
        hbox_depot_gold.addWidget(self.spin_client_deposits_gold); hbox_depot_gold.addWidget(self.lbl_client_deposits_gold_val)
        btn_det_depot_gold = QPushButton("🔍"); btn_det_depot_gold.setStyleSheet(btn_detail_style)
        btn_det_depot_gold.clicked.connect(lambda: self.show_client_details(filter_currency='OR', balance_type='DEPOT'))
        hbox_depot_gold.addWidget(btn_det_depot_gold)

        hbox_depot_silver = QHBoxLayout(); hbox_depot_silver.setContentsMargins(0,0,0,0)
        hbox_depot_silver.addWidget(self.spin_client_deposits_silver); hbox_depot_silver.addWidget(self.lbl_client_deposits_silver_val)
        btn_det_depot_silver = QPushButton("🔍"); btn_det_depot_silver.setStyleSheet(btn_detail_style)
        btn_det_depot_silver.clicked.connect(lambda: self.show_client_details(filter_currency='ARG', balance_type='DEPOT'))
        hbox_depot_silver.addWidget(btn_det_depot_silver)


        f_liabs.addRow("📉 Dettes Frs (DZD):", hbox_debt_dzd)
        f_liabs.addRow("🟡 Dettes Frs (Or g):", hbox_debt_gold)
        f_liabs.addRow("🥈 Dettes Frs (Argent g):", hbox_debt_silver)
        f_liabs.addRow("", btn_fetch_suppliers)
        hline_liab = QFrame(); hline_liab.setFrameShape(QFrame.HLine); hline_liab.setStyleSheet("color: #dee2e6;")
        f_liabs.addRow(hline_liab)
        f_liabs.addRow("🔒 Amanat (DZD):", hbox_depot_dzd)
        f_liabs.addRow("🟡 Amanat (Or g):", hbox_depot_gold)
        f_liabs.addRow("🥈 Amanat (Argent g):", hbox_depot_silver)

        mid_layout.addWidget(grp_assets)
        mid_layout.addWidget(grp_liabs)
        layout.addLayout(mid_layout)

        # ==========================================
        # 4. Résultat Zakat (Net & Montant)
        # ==========================================
        res_frame = QFrame()
        res_frame.setStyleSheet("""
            QFrame { background-color: #ffffff; border: 2px solid #e0e6ed; border-radius: 10px; }
            QLabel { border: none; }
        """)
        res_layout = QVBoxLayout(res_frame)
        res_layout.setContentsMargins(20, 20, 20, 20)
        
        row1 = QHBoxLayout()
        self.lbl_net = QLabel("0.00 DA"); self.lbl_net.setStyleSheet("font-size: 20px; font-weight: bold; color: #d35400;")
        lbl_net_title = QLabel("Net Zakatiel (Actifs - Passifs) :")
        lbl_net_title.setStyleSheet("color: #34495e; font-size: 15px; font-weight: bold;")
        row1.addWidget(lbl_net_title); row1.addStretch(); row1.addWidget(self.lbl_net)
        
        row2 = QHBoxLayout()
        self.lbl_zakat = QLabel("0.00 DA"); self.lbl_zakat.setStyleSheet("font-size: 28px; font-weight: 900; color: #27ae60;")
        lbl_zakat_title = QLabel("MONTANT ZAKAT (2.5%) :")
        lbl_zakat_title.setStyleSheet("color: #2c3e50; font-size: 16px; font-weight: bold;")
        row2.addWidget(lbl_zakat_title); row2.addStretch(); row2.addWidget(self.lbl_zakat)
        
        self.lbl_status = QLabel(""); 
        self.lbl_status.setAlignment(Qt.AlignCenter)
        self.lbl_status.setStyleSheet("font-size: 16px;")
        
        hline = QFrame(); hline.setFrameShape(QFrame.HLine); hline.setStyleSheet("background-color: #e0e6ed;")
        res_layout.addLayout(row1)
        res_layout.addWidget(hline)
        res_layout.addLayout(row2)
        res_layout.addWidget(self.lbl_status)
        
        layout.addWidget(res_frame)

        scroll_area.setWidget(scroll_content)
        main_layout.addWidget(scroll_area)


    def load_treasury_data(self):
        self.tree.clear()
        self.total_liquidity_dzd = 0.0
        
        try:
            currencies = {}
            try:
                for c in self.manager.currencies.get_all_currencies():
                    currencies[c['code']] = float(c.get('exchange_rate', 1.0))
            except: currencies = {'DZD': 1.0}

            data = self.manager.cash_box.get_treasury_status()
            
            for loc in data:
                loc_total_dzd = 0.0
                root_item = QTreeWidgetItem(self.tree)
                root_item.setText(0, f"{loc['name']} ({'Coffre' if loc['type']=='SAFE' else 'Caisse'})")
                root_item.setExpanded(True) 
                
                balances = loc.get('balances', {})
                children_added = 0
                
                for curr_code, amount in balances.items():
                    amount = float(amount)
                    if amount == 0: 
                        continue
                    
                    if curr_code.upper() in ['OR', 'OR (GLOBAL)']:
                        rate = self.spin_gold_price.value() 
                        val_dzd = amount * rate
                        curr_display = "Or (g)"
                    elif curr_code.upper() in ['ARG', 'ARGENT']:
                        rate = self.spin_silver_price.value() 
                        val_dzd = amount * rate
                        curr_display = "Argent (g)"
                    else:
                        rate = currencies.get(curr_code, 1.0)
                        val_dzd = amount * rate
                        curr_display = curr_code
                        
                    loc_total_dzd += val_dzd
                    
                    child = QTreeWidgetItem(root_item)
                    child.setText(0, f"   ↳ {curr_display}")
                    child.setText(1, f"{amount:,.2f}")
                    child.setText(2, f"{rate:,.2f}" if curr_display != 'DZD' else "-")
                    child.setText(3, f"{val_dzd:,.2f}")
                    child.setTextAlignment(1, Qt.AlignRight); child.setTextAlignment(2, Qt.AlignCenter); child.setTextAlignment(3, Qt.AlignRight)
                    
                    if curr_display == 'DZD': child.setForeground(0, QColor("#27ae60"))
                    elif 'Or' in curr_display: child.setForeground(0, QColor("#d35400"))
                    elif 'Argent' in curr_display: child.setForeground(0, QColor("#7f8c8d"))
                    else: child.setForeground(0, QColor("#2980b9"))
                    
                    children_added += 1

                if children_added == 0 and loc_total_dzd == 0:
                    idx = self.tree.indexOfTopLevelItem(root_item)
                    if idx >= 0: self.tree.takeTopLevelItem(idx)
                    continue

                root_item.setText(3, f"{loc_total_dzd:,.2f}")
                root_item.setTextAlignment(3, Qt.AlignRight)
                font = root_item.font(0); font.setBold(True); font.setPointSize(12)
                root_item.setFont(0, font); root_item.setFont(3, font)
                
                for i in range(4): root_item.setBackground(i, QColor("#f4f6f6"))
                self.total_liquidity_dzd += loc_total_dzd

            self.lbl_total_cash.setText(f"Total Évalué: {self.total_liquidity_dzd:,.2f} DA")
            self.calculate_totals()

        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def show_client_details(self, filter_currency='DZD', balance_type='CREANCE'):
        try:
            details_data =[]

            if balance_type == 'CREANCE':
                clients = self.manager.clients.get_all_clients()
                for cl in clients:
                    balances = self.manager.clients.get_client_current_balances(cl['id'])
                    for b in balances:
                        val = float(b['balance'])
                        if val > 0:  
                            is_dzd = (b.get('name') == 'DZD' or b.get('code') == 'DZD')
                            is_silver = ('ARG' in str(b.get('name','')).upper() or 'ARG' in str(b.get('code','')).upper() or b.get('metal_type_id') in [6,7])
                            is_gold = ('OR' in str(b.get('name','')).upper() or 'OR' in str(b.get('code','')).upper() or b.get('metal_type_id') in [1,2,3,4,5]) and not is_silver
                            
                            if (filter_currency == 'DZD' and is_dzd) or \
                               (filter_currency == 'OR' and is_gold) or \
                               (filter_currency == 'ARG' and is_silver):
                                
                                type_name = 'DZD' if is_dzd else ('Argent (g)' if is_silver else 'Or (g)')
                                details_data.append({
                                    'name': cl.get('name', f"Client ID: {cl['id']}"),
                                    'type': type_name,
                                    'amount': val
                                })

            elif balance_type == 'DEPOT':
                if hasattr(self.manager, 'customers'): 
                    customers = self.manager.customers.get_all_customers_with_balances()
                    for cust in customers:
                        for b in cust.get('balances', []):
                            val = float(b['balance'])
                            if val > 0:  
                                is_dzd = (b.get('code') == 'DZD')
                                is_silver = ('ARG' in str(b.get('code','')).upper())
                                is_gold = ('OR' in str(b.get('code','')).upper()) and not is_silver
                                
                                if (filter_currency == 'DZD' and is_dzd) or \
                                   (filter_currency == 'OR' and is_gold) or \
                                   (filter_currency == 'ARG' and is_silver):
                                    
                                    type_name = 'DZD' if is_dzd else ('Argent (g)' if is_silver else 'Or (g)')
                                    details_data.append({
                                        'name': cust.get('name', f"Customer ID: {cust['id']}"),
                                        'type': type_name,
                                        'amount': val
                                    })

            title = f"Détails {'Créances (Actifs)' if balance_type == 'CREANCE' else 'Dépôts / Amanat (Passifs)'} ({filter_currency})"
            dlg = DetailsDialog(title, details_data, self)
            dlg.exec()
            
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'afficher les détails: {e}")

    def show_supplier_details(self, filter_currency='DZD'):
        try:
            details_data =[]
            suppliers = self.manager.suppliers.get_all_suppliers()
            for sup in suppliers:
                balances = self.manager.suppliers.get_supplier_current_balances(sup['id'])
                for b in balances:
                    val = float(b['balance'])
                    if val > 0:
                        is_dzd = b.get('type') == 'CURRENCY' and b.get('name') == 'DZD'
                        is_silver = ('ARG' in str(b.get('name','')).upper() or b.get('metal_type_id') in [6,7])
                        is_gold = ('OR' in str(b.get('name','')).upper() or b.get('metal_type_id') in [1,2,3,4,5]) and not is_silver
                        
                        if (filter_currency == 'DZD' and is_dzd) or \
                           (filter_currency == 'OR' and is_gold) or \
                           (filter_currency == 'ARG' and is_silver):
                           
                            type_name = 'DZD' if is_dzd else ('Argent (g)' if is_silver else 'Or (g)')
                            details_data.append({
                                'name': sup.get('name', f"Frs ID: {sup['id']}"),
                                'type': type_name,
                                'amount': val
                            })
            
            title = f"Détails Dettes Fournisseurs ({filter_currency})"
            dlg = DetailsDialog(title, details_data, self)
            dlg.exec()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'afficher les détails: {e}")

    def auto_fetch_clients(self):
        try:
            creances_dzd = 0.0
            creances_gold = 0.0
            creances_silver = 0.0
            
            depots_dzd = 0.0
            depots_gold = 0.0
            depots_silver = 0.0
            
            clients = self.manager.clients.get_all_clients()
            for cl in clients:
                balances = self.manager.clients.get_client_current_balances(cl['id'])
                for b in balances:
                    val = float(b['balance'])
                    if val > 0:
                        is_dzd = (b.get('name') == 'DZD' or b.get('code') == 'DZD')
                        is_silver = ('ARG' in str(b.get('name','')).upper() or 'ARG' in str(b.get('code','')).upper() or b.get('metal_type_id') in [6,7])
                        is_gold = ('OR' in str(b.get('name','')).upper() or 'OR' in str(b.get('code','')).upper() or b.get('metal_type_id') in [1,2,3,4,5]) and not is_silver
                        
                        if is_dzd: creances_dzd += val
                        elif is_silver: creances_silver += val
                        elif is_gold: creances_gold += val

            if hasattr(self.manager, 'customers'):
                customers = self.manager.customers.get_all_customers_with_balances()
                for cust in customers:
                    for b in cust.get('balances',[]):
                        val = float(b['balance'])
                        if val > 0:
                            is_dzd = (b.get('code') == 'DZD')
                            is_silver = ('ARG' in str(b.get('code','')).upper())
                            is_gold = ('OR' in str(b.get('code','')).upper()) and not is_silver
                            
                            if is_dzd: depots_dzd += val
                            elif is_silver: depots_silver += val
                            elif is_gold: depots_gold += val

            self.spin_credits_dzd.setValue(creances_dzd)
            self.spin_credits_gold.setValue(creances_gold)
            self.spin_credits_silver.setValue(creances_silver)
            
            self.spin_client_deposits_dzd.setValue(depots_dzd)
            self.spin_client_deposits_gold.setValue(depots_gold)
            self.spin_client_deposits_silver.setValue(depots_silver)
            
            QMessageBox.information(self, "Succès", "Créances et Dépôts importés avec succès.")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur d'importation: {e}")

    def auto_fetch_suppliers(self):
        try:
            total_dzd = 0.0
            total_gold = 0.0
            total_silver = 0.0
            
            suppliers = self.manager.suppliers.get_all_suppliers()
            for sup in suppliers:
                balances = self.manager.suppliers.get_supplier_current_balances(sup['id'])
                for b in balances:
                    val = float(b['balance'])
                    if val > 0:
                        is_dzd = b.get('type') == 'CURRENCY' and b.get('name') == 'DZD'
                        is_silver = ('ARG' in str(b.get('name','')).upper() or b.get('metal_type_id') in [6,7])
                        is_gold = ('OR' in str(b.get('name','')).upper() or b.get('metal_type_id') in [1,2,3,4,5]) and not is_silver
                        
                        if is_dzd: total_dzd += val
                        elif is_silver: total_silver += val
                        elif is_gold: total_gold += val
                            
            self.spin_debts_dzd.setValue(total_dzd)
            self.spin_debts_gold.setValue(total_gold)
            self.spin_debts_silver.setValue(total_silver)
            
            QMessageBox.information(self, "Succès", "Dettes fournisseurs importées avec succès.")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur d'importation: {e}")

    def calculate_totals(self):
        price_gold = self.spin_gold_price.value()
        price_silver = self.spin_silver_price.value()
        
        nissab = price_gold * 85.0
        self.lbl_nissab.setText(f"Nissab (85g Or): {nissab:,.2f} DA")
        
        # Actifs Or & Argent -> DZD
        credits_gold_in_dzd = self.spin_credits_gold.value() * price_gold
        self.lbl_credits_gold_val.setText(f"(Équiv: {credits_gold_in_dzd:,.2f} DA)")
        
        credits_silver_in_dzd = self.spin_credits_silver.value() * price_silver
        self.lbl_credits_silver_val.setText(f"(Équiv: {credits_silver_in_dzd:,.2f} DA)")
        
        # Passifs Dettes Or & Argent -> DZD
        debts_gold_in_dzd = self.spin_debts_gold.value() * price_gold
        self.lbl_debts_gold_val.setText(f"(Équiv: {debts_gold_in_dzd:,.2f} DA)")
        
        debts_silver_in_dzd = self.spin_debts_silver.value() * price_silver
        self.lbl_debts_silver_val.setText(f"(Équiv: {debts_silver_in_dzd:,.2f} DA)")
        
        # Passifs Amanat Or & Argent -> DZD
        deposits_gold_in_dzd = self.spin_client_deposits_gold.value() * price_gold
        self.lbl_client_deposits_gold_val.setText(f"(Équiv: {deposits_gold_in_dzd:,.2f} DA)")
        
        deposits_silver_in_dzd = self.spin_client_deposits_silver.value() * price_silver
        self.lbl_client_deposits_silver_val.setText(f"(Équiv: {deposits_silver_in_dzd:,.2f} DA)")
        
        # Total Actifs
        total_assets = (self.total_liquidity_dzd + 
                        self.spin_stock_dzd.value() + 
                        self.spin_credits_dzd.value() + 
                        credits_gold_in_dzd + 
                        credits_silver_in_dzd)
        
        # Total Passifs
        total_liabs = (self.spin_debts_dzd.value() + 
                       debts_gold_in_dzd + 
                       debts_silver_in_dzd +
                       self.spin_client_deposits_dzd.value() + 
                       deposits_gold_in_dzd +
                       deposits_silver_in_dzd)
        
        net = total_assets - total_liabs
        
        self.lbl_net.setText(f"{net:,.2f} DA")
        
        if net >= nissab and nissab > 0:
            zakat = net * 0.025
            self.lbl_zakat.setText(f"{zakat:,.2f} DA")
            self.lbl_status.setText("✅ Nissab Atteint (Zakat Obligatoire)")
            self.lbl_status.setStyleSheet("color: #27ae60; font-weight: bold; border: none;")
        else:
            self.lbl_zakat.setText("0.00 DA")
            self.lbl_status.setText("❌ Inférieur au Nissab (Pas de Zakat)")
            self.lbl_status.setStyleSheet("color: #e74c3c; font-weight: bold; border: none;")