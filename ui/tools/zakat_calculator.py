# ui/tools/zakat_calculator.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QPushButton, 
    QDoubleSpinBox, QGroupBox, QFormLayout, QMessageBox, 
    QTreeWidget, QTreeWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QColor, QIcon
import qtawesome as qta

class ZakatCalculatorDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Calculatrice Zakat (زكاة المال - تفصيلي)")
        self.resize(1000, 850)
        
        self.total_liquidity_dzd = 0.0
        
        self.init_ui()
        self.load_treasury_data()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # 1. الشريط العلوي: النصاب
        top_frame = QFrame()
        top_frame.setStyleSheet("background-color: #fff; border: 1px solid #ddd; border-radius: 8px;")
        top_layout = QHBoxLayout(top_frame)
        
        title_lbl = QLabel("Hissab Zakat")
        title_lbl.setStyleSheet("font-size: 22px; font-weight: 900; color: #2c3e50;")
        
        self.spin_gold_price = QDoubleSpinBox()
        self.spin_gold_price.setRange(0, 1000000)
        self.spin_gold_price.setPrefix("Prix 24K: ")
        self.spin_gold_price.setSuffix(" DA")
        self.spin_gold_price.setValue(12000.00)
        self.spin_gold_price.setStyleSheet("font-size: 14px; font-weight: bold; color: #d35400; padding: 5px;")
        self.spin_gold_price.valueChanged.connect(self.calculate_totals)

        self.lbl_nissab = QLabel("---")
        self.lbl_nissab.setStyleSheet("font-size: 14px; font-weight: bold; color: #7f8c8d;")

        top_layout.addWidget(title_lbl)
        top_layout.addStretch()
        top_layout.addWidget(QLabel("Cours Or (24K):"))
        top_layout.addWidget(self.spin_gold_price)
        top_layout.addSpacing(15)
        top_layout.addWidget(self.lbl_nissab)
        
        layout.addWidget(top_frame)

        # 2. جدول الخزينة (Tree Widget)
        grp_treasury = QGroupBox("1. Trésorerie (Caisse & Coffre)")
        grp_treasury.setStyleSheet("QGroupBox { font-weight: bold; color: #2980b9; border: 1px solid #ccc; margin-top: 10px; }")
        t_layout = QVBoxLayout(grp_treasury)

        # استخدام QTreeWidget بدلاً من Table
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Emplacement / Devise", "Montant (Origine)", "Taux (Change)", "Valeur (DZD)"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tree.setAlternatingRowColors(True)
        self.tree.setStyleSheet("""
            QTreeWidget { font-size: 13px; }
            QTreeWidget::item { padding: 5px; }
        """)
        t_layout.addWidget(self.tree)

        # شريط المجموع للخزينة
        hbox_total_cash = QHBoxLayout()
        btn_refresh = QPushButton(" Actualiser")
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt"))
        btn_refresh.clicked.connect(self.load_treasury_data)
        
        self.lbl_total_cash = QLabel("Total Liquidité: 0.00 DA")
        self.lbl_total_cash.setStyleSheet("font-size: 16px; font-weight: bold; color: #2980b9;")
        
        hbox_total_cash.addWidget(btn_refresh)
        hbox_total_cash.addStretch()
        hbox_total_cash.addWidget(self.lbl_total_cash)
        t_layout.addLayout(hbox_total_cash)

        layout.addWidget(grp_treasury)

        # 3. الأصول والخصوم
        mid_layout = QHBoxLayout()
        
        # أصول
        grp_assets = QGroupBox("2. Autres Actifs (+)")
        grp_assets.setStyleSheet("QGroupBox { font-weight: bold; color: #27ae60; border: 1px solid #ccc; }")
        f_assets = QFormLayout(grp_assets)
        self.spin_stock = QDoubleSpinBox(); self.spin_stock.setRange(0, 10**11); self.spin_stock.setSuffix(" DA"); self.spin_stock.valueChanged.connect(self.calculate_totals)
        self.spin_credits = QDoubleSpinBox(); self.spin_credits.setRange(0, 10**11); self.spin_credits.setSuffix(" DA"); self.spin_credits.valueChanged.connect(self.calculate_totals)
        f_assets.addRow("📦 Stock (Marchandise):", self.spin_stock)
        f_assets.addRow("👥 Crédits (À recevoir):", self.spin_credits)
        
        # خصوم
        grp_liabs = QGroupBox("3. Passifs (-)")
        grp_liabs.setStyleSheet("QGroupBox { font-weight: bold; color: #c0392b; border: 1px solid #ccc; }")
        f_liabs = QFormLayout(grp_liabs)
        self.spin_debts = QDoubleSpinBox(); self.spin_debts.setRange(0, 10**11); self.spin_debts.setSuffix(" DA"); self.spin_debts.valueChanged.connect(self.calculate_totals)
        f_liabs.addRow("📉 Dettes (À payer):", self.spin_debts)
        
        mid_layout.addWidget(grp_assets)
        mid_layout.addWidget(grp_liabs)
        layout.addLayout(mid_layout)

        # 4. النتائج
        res_frame = QFrame()
        res_frame.setStyleSheet("background-color: #34495e; color: white; border-radius: 8px;")
        res_layout = QVBoxLayout(res_frame)
        
        row1 = QHBoxLayout()
        self.lbl_net = QLabel("Total Net: 0.00 DA"); self.lbl_net.setStyleSheet("font-size: 18px; font-weight: bold; color: #f1c40f;")
        row1.addWidget(QLabel("Net (Al-Hawl):")); row1.addStretch(); row1.addWidget(self.lbl_net)
        
        row2 = QHBoxLayout()
        self.lbl_zakat = QLabel("0.00 DA"); self.lbl_zakat.setStyleSheet("font-size: 32px; font-weight: 900; color: #2ecc71;")
        row2.addWidget(QLabel("MONTANT ZAKAT (2.5%):")); row2.addStretch(); row2.addWidget(self.lbl_zakat)
        
        self.lbl_status = QLabel(""); self.lbl_status.setAlignment(Qt.AlignCenter)
        
        res_layout.addLayout(row1)
        res_layout.addWidget(QFrame(frameShape=QFrame.HLine))
        res_layout.addLayout(row2)
        res_layout.addWidget(self.lbl_status)
        
        layout.addWidget(res_frame)

    def load_treasury_data(self):
        """تحميل البيانات وعرضها في شكل شجري"""
        self.tree.clear()
        self.total_liquidity_dzd = 0.0
        
        try:
            # 1. جلب العملات وأسعارها
            currencies = {}
            try:
                curr_list = self.manager.currencies.get_all_currencies()
                for c in curr_list:
                    rate = float(c.get('exchange_rate', 1.0))
                    currencies[c['code']] = rate if rate > 0 else 1.0
            except: currencies = {'DZD': 1.0}

            # 2. جلب الحالة من المدير
            data = self.manager.cash_box.get_treasury_status()
            
            for loc in data:
                # إنشاء عنصر الأب (الموقع)
                loc_total_dzd = 0.0
                root_item = QTreeWidgetItem(self.tree)
                root_item.setText(0, f"{loc['name']} ({'Coffre' if loc['type']=='SAFE' else 'Caisse'})")
                root_item.setExpanded(True) # توسيع افتراضي
                
                # إضافة الأبناء (العملات)
                balances = loc.get('balances', {})
                # ترتيب: DZD أولاً
                sorted_keys = sorted(balances.keys(), key=lambda x: x != 'DZD')
                
                for curr_code in sorted_keys:
                    amount = float(balances[curr_code])
                    if amount == 0: continue
                    
                    rate = currencies.get(curr_code, 1.0)
                    val_dzd = amount * rate
                    loc_total_dzd += val_dzd
                    
                    child = QTreeWidgetItem(root_item)
                    child.setText(0, f"   ↳ {curr_code}")
                    child.setText(1, f"{amount:,.2f}")
                    child.setText(2, f"{rate:,.2f}" if curr_code != 'DZD' else "-")
                    child.setText(3, f"{val_dzd:,.2f}")
                    child.setTextAlignment(1, Qt.AlignRight)
                    child.setTextAlignment(2, Qt.AlignCenter)
                    child.setTextAlignment(3, Qt.AlignRight)
                    
                    # تلوين
                    if curr_code == 'DZD': child.setForeground(0, QColor("#27ae60"))
                    else: child.setForeground(0, QColor("#e67e22"))

                # تحديث إجمالي الأب
                root_item.setText(3, f"{loc_total_dzd:,.2f}")
                root_item.setTextAlignment(3, Qt.AlignRight)
                font = root_item.font(0); font.setBold(True); font.setPointSize(11)
                root_item.setFont(0, font); root_item.setFont(3, font)
                root_item.setBackground(0, QColor("#f4f6f6"))
                root_item.setBackground(3, QColor("#f4f6f6"))
                
                self.total_liquidity_dzd += loc_total_dzd

            self.lbl_total_cash.setText(f"Total Liquidité: {self.total_liquidity_dzd:,.2f} DA")
            self.calculate_totals()

        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def calculate_totals(self):
        # 1. حساب النصاب
        price = self.spin_gold_price.value()
        nissab = price * 85.0
        self.lbl_nissab.setText(f"Nissab (85g): {nissab:,.2f} DA")
        
        # 2. الحسابات
        assets = self.total_liquidity_dzd + self.spin_stock.value() + self.spin_credits.value()
        net = assets - self.spin_debts.value()
        
        self.lbl_net.setText(f"{net:,.2f} DA")
        
        if net >= nissab:
            zakat = net * 0.025
            self.lbl_zakat.setText(f"{zakat:,.2f} DA")
            self.lbl_status.setText("✅ Nissab Atteint (Wajib)")
            self.lbl_status.setStyleSheet("color: #2ecc71; font-weight: bold;")
        else:
            self.lbl_zakat.setText("0.00 DA")
            self.lbl_status.setText("❌ Moins que Nissab (Pas de Zakat)")
            self.lbl_status.setStyleSheet("color: #e74c3c; font-weight: bold;")