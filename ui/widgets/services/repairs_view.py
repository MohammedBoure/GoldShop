# ui/widgets/services/repairs_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QDateEdit, QDialog,
    QDialogButtonBox, QCheckBox, QFrame, QRadioButton, QButtonGroup
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor
import qtawesome as qta
import datetime

# ============================================================
# 1. Dialog: Sélection d'Artisan
# ============================================================
class SelectArtisanDialog(QDialog):
    def __init__(self, artisans, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Envoyer à l'Artisan")
        self.setFixedWidth(300)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Sélectionnez l'artisan :"))
        self.combo = QComboBox()
        for art in artisans:
            self.combo.addItem(art['name'], art['id'])
        layout.addWidget(self.combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
    def get_selected_artisan(self):
        return self.combo.currentData()

# ============================================================
# 2. Dialog: Réception de l'Artisan (Mise à jour de la Caisse)
# ============================================================
class ReceiveFromArtisanDialog(QDialog):
    def __init__(self, weight_in, locations, currencies, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Retour de l'Artisan")
        self.setFixedWidth(450)
        self.weight_in = weight_in
        
        layout = QVBoxLayout(self)

        # --- 1. الأوزان ونوع المعدن ---
        grp_metal = QGroupBox("1. Métal, Poids & Différence")
        form_metal = QFormLayout(grp_metal)

        # 🟢 إضافة خيار نوع المعدن (ذهب أو فضة)
        self.combo_metal_type = QComboBox()
        self.combo_metal_type.addItem("Or (OR)", "OR")
        self.combo_metal_type.addItem("Argent (ARG)", "ARG")
        self.combo_metal_type.currentIndexChanged.connect(self.recalculate_all)

        self.lbl_weight_in = QLabel(f"{weight_in:.2f} g")
        self.lbl_weight_in.setStyleSheet("font-weight: bold; color: #7f8c8d;")
        
        self.spin_weight_out = QDoubleSpinBox()
        self.spin_weight_out.setRange(0, 10000); self.spin_weight_out.setDecimals(2); self.spin_weight_out.setSuffix(" g")
        self.spin_weight_out.setValue(weight_in)
        self.spin_weight_out.valueChanged.connect(self.recalculate_all)
        
        self.lbl_diff = QLabel("0.00 g")
        self.lbl_diff.setStyleSheet("font-weight: bold; color: #2980b9;")

        form_metal.addRow("Type de Métal:", self.combo_metal_type)
        form_metal.addRow("Poids Reçu (Entrée):", self.lbl_weight_in)
        form_metal.addRow("Poids Final (Sortie):", self.spin_weight_out)
        form_metal.addRow("Différence (Métal):", self.lbl_diff)
        layout.addWidget(grp_metal)

        # --- 2. خيارات التعامل مع الفرق ---
        grp_action = QGroupBox("2. Traitement de la Différence")
        vbox_action = QVBoxLayout(grp_action)
        
        # 🟢 تعديل النصوص لتشمل الذهب والفضة ولتوضيح أن الخيار الثاني هو مال (DA)
        self.radio_metal_debt = QRadioButton("Enregistrer comme Dette/Crédit (Grammes de Métal)")
        self.radio_convert_cash = QRadioButton("Convertir en ESPÈCES (Payer/Déduire en DA)")
        self.radio_metal_debt.setChecked(True)
        
        self.btn_group = QButtonGroup()
        self.btn_group.addButton(self.radio_metal_debt)
        self.btn_group.addButton(self.radio_convert_cash)
        
        self.radio_metal_debt.toggled.connect(self.toggle_metal_mode)
        self.radio_convert_cash.toggled.connect(self.toggle_metal_mode)

        self.container_price = QWidget()
        form_price = QFormLayout(self.container_price)
        self.spin_metal_price = QDoubleSpinBox()
        self.spin_metal_price.setRange(0, 1000000); self.spin_metal_price.setSuffix(" DA")
        self.spin_metal_price.setValue(12000) 
        self.spin_metal_price.valueChanged.connect(self.recalculate_all)
        form_price.addRow("Prix du Gramme (Calcul):", self.spin_metal_price)
        
        vbox_action.addWidget(self.radio_metal_debt)
        vbox_action.addWidget(self.radio_convert_cash)
        vbox_action.addWidget(self.container_price)
        layout.addWidget(grp_action)

        # --- 3. التكاليف والدفع ---
        grp_money = QGroupBox("3. Paiement Final")
        form_money = QFormLayout(grp_money)

        self.spin_labor_cost = QDoubleSpinBox()
        self.spin_labor_cost.setRange(0, 1000000); self.spin_labor_cost.setSuffix(" DA")
        self.spin_labor_cost.valueChanged.connect(self.recalculate_all)
        
        self.lbl_metal_value = QLabel("0.00 DA")
        self.lbl_total_due = QLabel("0.00 DA")
        self.lbl_total_due.setStyleSheet("font-size: 16px; font-weight: bold; color: #c0392b;")

        self.chk_pay_now = QCheckBox("Effectuer le paiement maintenant ?")
        self.chk_pay_now.toggled.connect(self.toggle_payment_source)
        
        self.combo_source = QComboBox()
        for loc in locations:
            icon = "fa5s.cash-register" if loc['type'] == 'REGISTER' else "fa5s.lock"
            self.combo_source.addItem(qta.icon(icon), f"{loc['name']} ({loc['type']})", loc['id'])
        
        self.combo_currency = QComboBox()
        for curr in currencies:
            self.combo_currency.addItem(curr['code'], curr['id'])

        form_money.addRow("Coût Main d'œuvre:", self.spin_labor_cost)
        form_money.addRow("Valeur du Métal (Diff):", self.lbl_metal_value)
        form_money.addRow("TOTAL À PAYER/ENREGISTRER:", self.lbl_total_due)
        form_money.addRow(self.chk_pay_now)
        form_money.addRow("Source (Caisse):", self.combo_source)
        form_money.addRow("Devise:", self.combo_currency)
        
        layout.addWidget(grp_money)

        # 🆕 مربع توضيح تأثير الخزنة
        self.lbl_coffre_impact = QLabel()
        self.lbl_coffre_impact.setAlignment(Qt.AlignCenter)
        self.lbl_coffre_impact.setWordWrap(True)
        layout.addWidget(self.lbl_coffre_impact)

        self.toggle_metal_mode()
        self.toggle_payment_source()
        self.recalculate_all()
        
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def toggle_metal_mode(self):
        is_cash_mode = self.radio_convert_cash.isChecked()
        self.container_price.setVisible(is_cash_mode)
        
        # تغيير السعر الافتراضي بناءً على نوع المعدن للمساعدة
        if is_cash_mode and self.spin_metal_price.value() in [12000, 250, 0]:
            if self.combo_metal_type.currentData() == "ARG":
                self.spin_metal_price.setValue(250)
            else:
                self.spin_metal_price.setValue(12000)
                
        self.recalculate_all()

    def toggle_payment_source(self):
        is_paying = self.chk_pay_now.isChecked()
        self.combo_source.setEnabled(is_paying)
        self.combo_currency.setEnabled(is_paying)
        self.update_impact_label()

    def recalculate_all(self):
        w_out = self.spin_weight_out.value()
        diff = w_out - self.weight_in
        
        sign = "+" if diff > 0 else ""
        color = "#27ae60" if diff > 0 else ("#c0392b" if diff < 0 else "#2980b9")
        self.lbl_diff.setText(f"{sign}{diff:.2f} g")
        self.lbl_diff.setStyleSheet(f"font-weight: bold; color: {color};")

        metal_cash_value = 0.0
        if self.radio_convert_cash.isChecked():
            price = self.spin_metal_price.value()
            metal_cash_value = diff * price 
            self.lbl_metal_value.setText(f"{metal_cash_value:,.2f} DA")
            if metal_cash_value > 0:
                self.lbl_metal_value.setStyleSheet("color: #c0392b;") 
            else:
                self.lbl_metal_value.setStyleSheet("color: #27ae60;") 
        else:
            metal_name = "Or" if self.combo_metal_type.currentData() == "OR" else "Argent"
            self.lbl_metal_value.setText(f"Enregistré en {metal_name} (0.00 DA)")
            self.lbl_metal_value.setStyleSheet("color: #7f8c8d;")

        labor = self.spin_labor_cost.value()
        total = labor + metal_cash_value 
        self.lbl_total_due.setText(f"{total:,.2f} DA")
        self.update_impact_label()

    def update_impact_label(self):
        w_out = self.spin_weight_out.value()
        diff = w_out - self.weight_in
        is_cash = self.radio_convert_cash.isChecked()
        metal_cash_value = diff * self.spin_metal_price.value() if is_cash else 0.0
        total_money = self.spin_labor_cost.value() + metal_cash_value 
        
        metal_name = "Or" if self.combo_metal_type.currentData() == "OR" else "Argent"
        
        messages = []

        # 1. التأثير المالي (DA)
        if self.chk_pay_now.isChecked():
            if total_money > 0:
                messages.append(f"⚠️ Espèces : {total_money:,.2f} DA seront RETIRÉS de la caisse.")
            elif total_money < 0:
                messages.append(f"🟢 Espèces : {abs(total_money):,.2f} DA seront DÉPOSÉS dans la caisse.")
        else:
            if total_money > 0:
                messages.append(f"ℹ️ Espèces : {total_money:,.2f} DA enregistrés comme DETTE (à payer).")
            elif total_money < 0:
                messages.append(f"ℹ️ Espèces : {abs(total_money):,.2f} DA enregistrés comme CRÉDIT (en votre faveur).")

        # 2. تأثير المعدن (Grammes)
        if not is_cash and diff != 0:
            if diff < 0:
                messages.append(f"⚖️ {metal_name} : {abs(diff):.2f} g enregistrés comme CRÉDIT (L'artisan vous doit).")
            else:
                messages.append(f"⚖️ {metal_name} : {diff:.2f} g enregistrés comme DETTE (Vous devez à l'artisan).")

        # تحديث الواجهة
        if not messages and total_money == 0:
            self.lbl_coffre_impact.setText("✅ Aucun mouvement financier ou métal.")
            self.lbl_coffre_impact.setStyleSheet("color: #27ae60; font-weight: bold; padding: 10px;")
        else:
            self.lbl_coffre_impact.setText("\n".join(messages))
            self.lbl_coffre_impact.setStyleSheet("color: #2c3e50; font-weight: bold; background-color: #ecf0f1; padding: 10px; border-radius: 5px; border: 1px solid #bdc3c7;")

    def get_data(self):
        w_out = self.spin_weight_out.value()
        diff = w_out - self.weight_in
        is_cash_convert = self.radio_convert_cash.isChecked()
        metal_price = self.spin_metal_price.value() if is_cash_convert else 0
        metal_cash_value = diff * metal_price if is_cash_convert else 0
        labor = self.spin_labor_cost.value()
        total_money = labor + metal_cash_value
        
        return {
            'weight_out': w_out,
            'metal_diff': diff,
            'metal_code': self.combo_metal_type.currentData(), # 🟢 إرجاع نوع المعدن
            'is_cash_convert': is_cash_convert,
            'metal_cash_value': metal_cash_value,
            'labor_cost': labor,
            'total_money_due': total_money,
            'pay_now': self.chk_pay_now.isChecked(),
            'source_id': self.combo_source.currentData(),
            'currency_id': self.combo_currency.currentData()
        }

# ============================================================
# 3. Dialog: Détails de Réparation (عرض التفاصيل الكاملة)
# ============================================================
class RepairDetailsDialog(QDialog):
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Détails de la Réparation #{data['id']}")
        self.setMinimumWidth(450)
        
        layout = QVBoxLayout(self)
        
        # Header
        header = QLabel(f"Réparation #{data['id']} - Statut: {data.get('status', 'Inconnu')}")
        header.setAlignment(Qt.AlignCenter)
        header.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c3e50; padding: 10px; background-color: #ecf0f1; border-radius: 5px;")
        layout.addWidget(header)
        
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setVerticalSpacing(10)
        
        def add_row(label, value, color="#2c3e50", bold=False):
            val_lbl = QLabel(str(value) if value else "-")
            weight = "bold" if bold else "normal"
            val_lbl.setStyleSheet(f"color: {color}; font-weight: {weight}; font-size: 14px;")
            form.addRow(QLabel(f"<b>{label}</b>"), val_lbl)
            
        add_row("Client :", data.get('client_name'))
        add_row("Téléphone :", data.get('client_phone'))
        add_row("Article :", data.get('item_description'))
        
        line1 = QFrame(); line1.setFrameShape(QFrame.HLine); line1.setStyleSheet("color: #bdc3c7;")
        form.addRow(line1)
        
        add_row("Artisan :", data.get('artisan_name'))
        add_row("Date de Réception :", str(data.get('received_date', ''))[:16])
        add_row("Date Prévue :", str(data.get('delivery_date', ''))[:10])
        add_row("Emplacement Actuel :", data.get('current_location'))
        
        line2 = QFrame(); line2.setFrameShape(QFrame.HLine); line2.setStyleSheet("color: #bdc3c7;")
        form.addRow(line2)
        
        w_in = float(data.get('weight_in') or 0)
        w_out = float(data.get('weight_out') or 0)
        diff = w_out - w_in if w_out > 0 else 0
        
        add_row("Poids Entrée :", f"{w_in:.2f} g")
        add_row("Poids Sortie :", f"{w_out:.2f} g" if w_out > 0 else "En attente")
        
        if w_out > 0:
            color = "#c0392b" if diff < 0 else ("#27ae60" if diff > 0 else "#2c3e50")
            add_row("Différence :", f"{diff:+.2f} g", color=color, bold=True)
            
        line3 = QFrame(); line3.setFrameShape(QFrame.HLine); line3.setStyleSheet("color: #bdc3c7;")
        form.addRow(line3)
        
        add_row("Coût Artisan (DA) :", f"{float(data.get('labor_cost') or 0):,.2f} DA", bold=True)
        add_row("Prix Client (DA) :", f"{float(data.get('client_price') or 0):,.2f} DA", color="#2980b9", bold=True)
        
        layout.addLayout(form)
        
        btn_close = QPushButton("Fermer")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.clicked.connect(self.accept)
        btn_close.setStyleSheet("background-color: #7f8c8d; color: white; padding: 8px; font-weight: bold; border-radius: 4px;")
        layout.addWidget(btn_close)

# ============================================================
# 4. Dialog: Edit Repair
# ============================================================
class EditRepairDialog(QDialog):
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Modifier Réparation #{data['id']}")
        self.setFixedWidth(400)
        
        layout = QFormLayout(self)
        
        self.inp_client = QLineEdit(data.get('client_name', ''))
        self.inp_phone = QLineEdit(data.get('client_phone', ''))
        self.inp_desc = QLineEdit(data.get('item_description', ''))
        
        self.spin_w_in = QDoubleSpinBox()
        self.spin_w_in.setRange(0, 10000); self.spin_w_in.setDecimals(2); self.spin_w_in.setSuffix(" g")
        self.spin_w_in.setValue(float(data.get('weight_in', 0)))
        
        self.spin_w_out = QDoubleSpinBox()
        self.spin_w_out.setRange(0, 10000); self.spin_w_out.setDecimals(2); self.spin_w_out.setSuffix(" g")
        self.spin_w_out.setValue(float(data.get('weight_out', 0) or 0))
        
        self.spin_labor = QDoubleSpinBox()
        self.spin_labor.setRange(0, 1000000); self.spin_labor.setSuffix(" DA")
        self.spin_labor.setValue(float(data.get('labor_cost', 0) or 0))
        
        self.spin_price = QDoubleSpinBox()
        self.spin_price.setRange(0, 1000000); self.spin_price.setSuffix(" DA")
        self.spin_price.setValue(float(data.get('client_price', 0)))

        layout.addRow("Client:", self.inp_client)
        layout.addRow("Téléphone:", self.inp_phone)
        layout.addRow("Description:", self.inp_desc)
        layout.addRow("Poids Entrée (g):", self.spin_w_in)
        layout.addRow("Poids Sortie (g):", self.spin_w_out)
        layout.addRow("Coût Artisan (DA):", self.spin_labor)
        layout.addRow("Prix Client (DA):", self.spin_price)
        
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_data(self):
        return (
            self.inp_client.text(), self.inp_phone.text(), self.inp_desc.text(),
            self.spin_w_in.value(), self.spin_w_out.value(), 
            self.spin_labor.value(), self.spin_price.value()
        )

# ============================================================
# RepairsView Class
# ============================================================
class RepairsView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        table_layout = QVBoxLayout()
        
        # ==========================================
        # 🆕 تقسيم الشريط العلوي إلى صفين لمنع التداخل
        # ==========================================
        toolbar_container = QVBoxLayout()
        toolbar_container.setSpacing(10) # مسافة بين الصفين
        
        # --- الصف الأول (Ligne 1): الفلاتر والبحث ---
        row1 = QHBoxLayout()
        
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate.currentDate().addMonths(-3))
        self.date_from.dateChanged.connect(self.load_data)

        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())
        self.date_to.dateChanged.connect(self.load_data)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Recherche...")
        self.search_input.setFixedHeight(32)
        self.search_input.textChanged.connect(self.filter_table)
        
        self.chk_history = QCheckBox("Historique Complet")
        self.chk_history.setToolTip("Cocher pour afficher aussi les réparations livrées et annulées")
        self.chk_history.stateChanged.connect(self.load_data)
        
        self.btn_refresh = QPushButton()
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.setFixedHeight(32)
        self.btn_refresh.clicked.connect(self.load_data)

        row1.addWidget(QLabel("Du:"))
        row1.addWidget(self.date_from)
        row1.addWidget(QLabel("Au:"))
        row1.addWidget(self.date_to)
        
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setFrameShadow(QFrame.Sunken)
        row1.addWidget(line)
        
        row1.addWidget(self.search_input)
        row1.addWidget(self.chk_history)
        row1.addStretch() # دفع زر التحديث إلى أقصى اليمين
        row1.addWidget(self.btn_refresh)
        
        # --- الصف الثاني (Ligne 2): أزرار الإجراءات ---
        row2 = QHBoxLayout()
        
        self.btn_send = QPushButton("Envoyer Artisan")
        self.btn_send.setIcon(qta.icon("fa5s.shipping-fast", color="#2980b9"))
        self.btn_send.clicked.connect(self.action_send_to_artisan)
        
        self.btn_receive = QPushButton("Recevoir Artisan")
        self.btn_receive.setIcon(qta.icon("fa5s.box-open", color="#27ae60"))
        self.btn_receive.clicked.connect(self.action_receive_from_artisan)
        
        self.btn_deliver = QPushButton("Livrer Client")
        self.btn_deliver.setIcon(qta.icon("fa5s.check-double", color="#8e44ad"))
        self.btn_deliver.clicked.connect(self.action_deliver_to_client)

        self.btn_edit = QPushButton("Modifier")
        self.btn_edit.setIcon(qta.icon("fa5s.edit", color="#f39c12"))
        self.btn_edit.clicked.connect(self.action_edit_repair)

        self.btn_details = QPushButton("Détails")
        self.btn_details.setIcon(qta.icon("fa5s.info-circle", color="#34495e"))
        self.btn_details.clicked.connect(self.action_show_details)

        row2.addWidget(self.btn_send)
        row2.addWidget(self.btn_receive)
        row2.addWidget(self.btn_deliver)
        row2.addWidget(self.btn_edit)
        row2.addWidget(self.btn_details)
        row2.addStretch() # محاذاة الأزرار لليسار لتبدو مرتبة
        
        # إضافة الصفين إلى الحاوية الأساسية للشريط
        toolbar_container.addLayout(row1)
        toolbar_container.addLayout(row2)
        
        table_layout.addLayout(toolbar_container)
        # ==========================================

        # إعداد الجدول
        self.table = QTableWidget()
        cols = ["ID", "Client", "Article", "Reçu le", "Poids In", "Statut", "Lieu", "Artisan"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.clicked.connect(self.on_table_click)
        
        table_layout.addWidget(self.table)
        
        # إعداد نموذج الإضافة (الجانب الأيمن)
        form_wrapper = QGroupBox("Nouvelle Réparation")
        form_wrapper.setFixedWidth(350)
        form_layout = QVBoxLayout(form_wrapper)
        
        form = QFormLayout()
        self.inp_client_name = QLineEdit()
        self.inp_client_phone = QLineEdit()
        self.inp_item_desc = QLineEdit()
        self.spin_weight_in = QDoubleSpinBox()
        self.spin_weight_in.setRange(0, 10000); self.spin_weight_in.setDecimals(2); self.spin_weight_in.setSuffix(" g")
        self.spin_client_price = QDoubleSpinBox()
        self.spin_client_price.setRange(0, 1000000); self.spin_client_price.setSuffix(" DA")
        self.date_delivery = QDateEdit()
        self.date_delivery.setDate(QDate.currentDate().addDays(3))
        self.date_delivery.setCalendarPopup(True)

        form.addRow("Client:", self.inp_client_name)
        form.addRow("Téléphone:", self.inp_client_phone)
        form.addRow("Article:", self.inp_item_desc)
        form.addRow("Poids Reçu:", self.spin_weight_in)
        form.addRow("Prix Client:", self.spin_client_price)
        form.addRow("Date Prévue:", self.date_delivery)
        
        form_layout.addLayout(form)
        
        self.btn_add = QPushButton("Créer Réparation")
        self.btn_add.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        self.btn_add.setProperty("class", "btn_primary")
        self.btn_add.clicked.connect(self.add_repair)
        
        self.btn_clear = QPushButton("Annuler")
        self.btn_clear.clicked.connect(self.clear_form)
        
        form_layout.addSpacing(20)
        form_layout.addWidget(self.btn_add)
        form_layout.addWidget(self.btn_clear)
        form_layout.addStretch()

        layout.addLayout(table_layout, stretch=1)
        layout.addWidget(form_wrapper)

        self.load_data()
        
    def load_data(self):
        self.table.setRowCount(0)
        filter_status = 'Active' 
        if self.chk_history.isChecked(): filter_status = None

        d_start = self.date_from.date().toPython()
        d_end = self.date_to.date().toPython()

        repairs = self.manager.repairs.get_all_repairs(
            status_filter=filter_status, 
            start_date=d_start, 
            end_date=d_end
        )
        
        for row, rep in enumerate(repairs):
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(str(rep['id'])))
            self.table.setItem(row, 1, QTableWidgetItem(rep['client_name']))
            self.table.setItem(row, 2, QTableWidgetItem(rep['item_description']))
            date_recv = rep['received_date']
            if isinstance(date_recv, datetime.datetime): date_recv = date_recv.strftime("%Y-%m-%d")
            self.table.setItem(row, 3, QTableWidgetItem(str(date_recv)))
            self.table.setItem(row, 4, QTableWidgetItem(f"{rep['weight_in']:.2f}"))
            
            status = rep['status']
            item_status = QTableWidgetItem(status)
            if status == 'Received': item_status.setForeground(QColor("#e67e22"))
            elif status == 'SentToArtisan': item_status.setForeground(QColor("#3498db"))
            elif status == 'Ready': item_status.setForeground(QColor("#27ae60"))
            elif status == 'Delivered': item_status.setForeground(QColor("#7f8c8d"))
            self.table.setItem(row, 5, item_status)
            self.table.setItem(row, 6, QTableWidgetItem(rep.get('current_location', '')))
            self.table.setItem(row, 7, QTableWidgetItem(rep.get('artisan_name', '-')))
            self.table.item(row, 0).setData(Qt.UserRole, rep)
        self.update_buttons_state()

    def add_repair(self):
        client = self.inp_client_name.text().strip()
        phone = self.inp_client_phone.text().strip()
        desc = self.inp_item_desc.text().strip()
        w_in = self.spin_weight_in.value()
        price = self.spin_client_price.value()
        date_del = self.date_delivery.date().toPython()
        
        if not client or not desc:
            QMessageBox.warning(self, "Attention", "Nom et description obligatoires.")
            return

        new_id = self.manager.repairs.add_repair(client, desc, phone, w_in, price, date_del)
        if new_id:
            QMessageBox.information(self, "Succès", "Ajouté.")
            self.clear_form()
            self.load_data()
    
    def action_edit_repair(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        dlg = EditRepairDialog(data, self)
        if dlg.exec():
            name, phone, desc, w_in, w_out, labor, price = dlg.get_data()
            success = self.manager.repairs.update_repair(data['id'], name, phone, desc, w_in, w_out, labor, price)
            if success:
                self.load_data()
                QMessageBox.information(self, "Succès", "Mise à jour effectuée.")

    def action_show_details(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        dlg = RepairDetailsDialog(data, self)
        dlg.exec()

    def action_send_to_artisan(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        # فلترة الحرفيين فقط
        all_suppliers = self.manager.suppliers.get_all_suppliers()
        only_artisans = [s for s in all_suppliers if s.get('supplier_type') in ['ARTISAN', 'BOTH']]
        
        dlg = SelectArtisanDialog(only_artisans, self)
        if dlg.exec():
            artisan_id = dlg.get_selected_artisan()
            if artisan_id:
                if self.manager.repairs.send_to_artisan(data['id'], artisan_id):
                    self.load_data()
                    QMessageBox.information(self, "Succès", "Envoyé.")

    def action_receive_from_artisan(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        repair_id = data['id']
        artisan_id = data.get('artisan_id')
        artisan_name = data.get('artisan_name', 'Artisan')
        w_in = float(data.get('weight_in', 0))
        
        locations = self.manager.treasury.get_all_locations(only_active=True)
        currencies = self.manager.currencies.get_all_currencies()
        
        # 🟢 جلب معرّف الذهب والفضة من قاعدة البيانات
        or_currency_id = next((c['id'] for c in currencies if c['code'] == 'OR'), None)
        arg_currency_id = next((c['id'] for c in currencies if c['code'] == 'ARG'), None)
        
        if or_currency_id is None or arg_currency_id is None:
            QMessageBox.critical(self, "Erreur système", "Les devises 'OR' ou 'ARG' n'existent pas dans la base de données!")
            return

        dlg = ReceiveFromArtisanDialog(w_in, locations, currencies, self)
        if dlg.exec():
            res = dlg.get_data()
            
            # تحديد المعرّف والاسم الصحيح بناءً على اختيار المستخدم (ذهب أو فضة)
            metal_code = res['metal_code']
            metal_curr_id = or_currency_id if metal_code == 'OR' else arg_currency_id
            metal_name = "Or" if metal_code == 'OR' else "Argent"
            
            # خطوة 1: تسجيل فاتورة الحرفي كدين علينا
            if artisan_id:
                debt_items = []
                
                # أجرة الحرفي
                if res['labor_cost'] > 0:
                    debt_items.append({
                        'mode': 'MONEY',
                        'source_id': res['currency_id'], 
                        'source_name': f"Main d'oeuvre (Rép #{repair_id})",
                        'value': res['labor_cost']
                    })
                    
                # فرق المعدن (ذهب أو فضة)
                if res['metal_diff'] != 0:
                    if res['is_cash_convert']:
                        debt_items.append({
                            'mode': 'MONEY',
                            'source_id': res['currency_id'], 
                            'source_name': f"Compensation {metal_name} ({res['metal_diff']:+.2f}g)",
                            'value': res['metal_cash_value'] 
                        })
                    else:
                        debt_items.append({
                            'mode': 'METAL',
                            'source_id': metal_curr_id, # ⬅️ نرسل الـ ID الصحيح للذهب أو الفضة
                            'source_name': f"Ecart {metal_name} (Rép #{repair_id})",
                            'value': res['metal_diff']
                        })
                
                if debt_items:
                    self.manager.suppliers.process_multi_mode_settlement(
                        artisan_id, 
                        {
                            'items': debt_items,
                            'coffre_id': None,
                            'apply_to_coffre': False,
                            'is_purchase': True
                        }, 
                        user_id=1
                    )
            
            # خطوة 2: الدفع من الخزنة
            if res['pay_now'] and res['total_money_due'] != 0 and artisan_id:
                payment_items = [{
                    'mode': 'MONEY',
                    'source_id': res['currency_id'],
                    'source_name': f"Règlement Immédiat (Rép #{repair_id})",
                    'value': res['total_money_due']
                }]
                
                self.manager.suppliers.process_multi_mode_settlement(
                    artisan_id, 
                    {
                        'items': payment_items,
                        'coffre_id': res['source_id'],
                        'apply_to_coffre': True,
                        'is_purchase': False
                    }, 
                    user_id=1
                )
            
            if self.manager.repairs.receive_from_artisan(repair_id, res['weight_out'], res['labor_cost']):
                self.load_data()
                QMessageBox.information(self, "Succès", "Réception validée et compte artisan mis à jour.")

    def action_deliver_to_client(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        repair_id = data['id']
        client_name = data.get('client_name', 'Client')
        try: 
            client_price = float(data.get('client_price', 0))
        except: 
            client_price = 0.0
            
        # جلب الخزنات والعملات
        locations = self.manager.treasury.get_all_locations(only_active=True)
        currencies = self.manager.currencies.get_all_currencies()
        
        # فتح النافذة الجديدة
        dlg = DeliverToClientDialog(repair_id, client_name, client_price, locations, currencies, self)
        
        if dlg.exec():
            res = dlg.get_data()
            
            # تغيير حالة الإصلاح إلى (تم التسليم)
            if self.manager.repairs.deliver_to_client(repair_id):
                
                # إذا اختار الدفع وكان المبلغ أكبر من الصفر
                if res['pay_now'] and res['amount'] > 0:
                    try:
                        # إضافة الأموال إلى الخزنة التي اختارها المستخدم وبالعملة التي حددها
                        self.manager.cash_box.add_transaction(
                            location_id=res['location_id'], 
                            currency_id=res['currency_id'], 
                            amount=res['amount'],
                            transaction_type='SERVICE',
                            description=f"Paiement Réparation #{repair_id}: {client_name}"
                        )
                    except Exception as e:
                        QMessageBox.warning(self, "Attention", f"La réparation a été livrée, mais l'enregistrement en caisse a échoué: {str(e)}")
                        
                self.load_data()

    def on_table_click(self):
        self.update_buttons_state()

    def update_buttons_state(self):
        row = self.table.currentRow()
        has_selection = (row >= 0)
        
        self.btn_edit.setEnabled(has_selection)
        self.btn_details.setEnabled(has_selection) 
        
        if not has_selection:
            self.btn_send.setEnabled(False)
            self.btn_receive.setEnabled(False)
            self.btn_deliver.setEnabled(False)
            return
            
        status = self.table.item(row, 5).text()
        if status == 'Received':
            self.btn_send.setEnabled(True); self.btn_receive.setEnabled(False); self.btn_deliver.setEnabled(False)
        elif status == 'SentToArtisan':
            self.btn_send.setEnabled(False); self.btn_receive.setEnabled(True); self.btn_deliver.setEnabled(False)
        elif status == 'Ready':
            self.btn_send.setEnabled(False); self.btn_receive.setEnabled(False); self.btn_deliver.setEnabled(True)
        else:
            self.btn_send.setEnabled(False); self.btn_receive.setEnabled(False); self.btn_deliver.setEnabled(False)

    def filter_table(self):
        text = self.search_input.text().lower()
        for row in range(self.table.rowCount()):
            client = self.table.item(row, 1).text().lower()
            item_id = self.table.item(row, 0).text().lower()
            if text in client or text in item_id:
                self.table.setRowHidden(row, False)
            else:
                self.table.setRowHidden(row, True)

    def clear_form(self):
        self.inp_client_name.clear()
        self.inp_client_phone.clear()
        self.inp_item_desc.clear()
        self.spin_weight_in.setValue(0)
        self.spin_client_price.setValue(0)

class DeliverToClientDialog(QDialog):
    def __init__(self, repair_id, client_name, initial_price, locations, currencies, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Livraison Réparation #{repair_id}")
        self.setFixedWidth(400)
        
        layout = QVBoxLayout(self)
        
        # معلومات العميل
        lbl_info = QLabel(f"<b>Client:</b> {client_name}")
        lbl_info.setStyleSheet("font-size: 14px; margin-bottom: 10px; color: #2c3e50;")
        layout.addWidget(lbl_info)
        
        form = QFormLayout()
        
        # السعر (قابل للتعديل و يظهر فيه السعر المبدئي تلقائياً)
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 10000000)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setValue(initial_price)
        self.spin_amount.setStyleSheet("font-size: 14px; font-weight: bold; color: #27ae60;")
        
        # اختيار العملة
        self.combo_currency = QComboBox()
        for curr in currencies:
            self.combo_currency.addItem(curr['code'], curr['id'])
            
        self.combo_currency.currentIndexChanged.connect(self.update_suffix)
        
        # اختيار الخزنة (المكان الذي ستوضع فيه الأموال)
        self.combo_source = QComboBox()
        for loc in locations:
            icon = "fa5s.cash-register" if loc.get('type') == 'REGISTER' else "fa5s.lock"
            self.combo_source.addItem(qta.icon(icon), f"{loc['name']}", loc['id'])
            
        # خيار في حال أراد التسليم دون الدفع الآن
        self.chk_pay = QCheckBox("Encaisser le paiement maintenant dans la caisse")
        self.chk_pay.setChecked(True)
        self.chk_pay.setStyleSheet("font-weight: bold; margin-top: 10px;")
        self.chk_pay.toggled.connect(self.toggle_payment)
        
        form.addRow("Montant Final (Saisi manuellement):", self.spin_amount)
        form.addRow("Devise:", self.combo_currency)
        form.addRow("Caisse de réception:", self.combo_source)
        
        layout.addLayout(form)
        layout.addWidget(self.chk_pay)
        
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)
        
        self.update_suffix()

    def update_suffix(self):
        curr_code = self.combo_currency.currentText()
        # 🟢 تعديل التحديث ليتعرف على كل من الذهب والفضة ويضيف (g) بدلاً من (DA)
        if curr_code in ['OR', 'ARG']:
            self.spin_amount.setSuffix(" g")
        else:
            self.spin_amount.setSuffix(" DA")

    def toggle_payment(self):
        is_checked = self.chk_pay.isChecked()
        self.spin_amount.setEnabled(is_checked)
        self.combo_currency.setEnabled(is_checked)
        self.combo_source.setEnabled(is_checked)

    def get_data(self):
        return {
            'pay_now': self.chk_pay.isChecked(),
            'amount': self.spin_amount.value(),
            'location_id': self.combo_source.currentData(),
            'currency_id': self.combo_currency.currentData()
        }