# ui/widgets/sales/sales_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QFrame, QSplitter,
    QStackedWidget, QDialog, QAbstractItemView, QAbstractSpinBox, 
    QCheckBox
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QColor
import qtawesome as qta
import traceback

# ============================================================
# 1. نافذة الدفع المتعدد (كما هي بتصميمك)
# ============================================================

class AuditDialog(QDialog):
    """نافذة الفحص المفاجئ للمدير"""
    def __init__(self, expected_amount, manager, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Contrôle de Caisse (Audit)")
        self.resize(450, 400)
        self.manager = manager
        self.expected_amount = expected_amount
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Header
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon("fa5s.clipboard-check", color="#e67e22").pixmap(50, 50))
        lbl_icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_icon)
        
        lbl_title = QLabel("Audit de Caisse (Vérification)")
        lbl_title.setAlignment(Qt.AlignCenter)
        lbl_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #d35400;")
        layout.addWidget(lbl_title)

        form = QFormLayout()
        
        # كلمة سر المدير (للأمان)
        self.txt_admin_pass = QLineEdit()
        self.txt_admin_pass.setEchoMode(QLineEdit.Password)
        self.txt_admin_pass.setPlaceholderText("Mot de passe Admin")
        form.addRow("Autorisation:", self.txt_admin_pass)
        
        # المبلغ الموجود
        self.spin_counted = QDoubleSpinBox()
        self.spin_counted.setRange(-1000000, 1000000)
        self.spin_counted.setDecimals(2)
        self.spin_counted.setSuffix(" DZD")
        self.spin_counted.setStyleSheet("font-size: 18px; font-weight: bold;")
        self.spin_counted.valueChanged.connect(self.update_diff)
        form.addRow("Montant Trouvé:", self.spin_counted)
        
        # الفرق
        self.lbl_diff = QLabel("---")
        self.lbl_diff.setStyleSheet("font-weight: bold; font-size: 14px;")
        form.addRow("Écart:", self.lbl_diff)
        
        self.txt_notes = QLineEdit()
        form.addRow("Note:", self.txt_notes)
        
        layout.addLayout(form)
        
        btn_audit = QPushButton("Enregistrer l'Audit")
        btn_audit.setStyleSheet("background-color: #e67e22; color: white; font-weight: bold; padding: 10px;")
        btn_audit.clicked.connect(self.save_audit)
        layout.addWidget(btn_audit)

    def update_diff(self):
        val = self.spin_counted.value()
        diff = val - self.expected_amount
        self.lbl_diff.setText(f"{diff:+,.2f} DZD")
        if diff < 0: self.lbl_diff.setStyleSheet("color: red; font-weight: bold; font-size: 14px;")
        elif diff > 0: self.lbl_diff.setStyleSheet("color: green; font-weight: bold; font-size: 14px;")
        else: self.lbl_diff.setStyleSheet("color: black; font-weight: bold; font-size: 14px;")

    def save_audit(self):
        pwd = self.txt_admin_pass.text()
        # هنا نتحقق من الباسورد
        if not self.manager.users.verify_admin_password(pwd):
            QMessageBox.critical(self, "Erreur", "Mot de passe incorrect ou droits insuffisants.")
            return
        self.accept()

    def get_data(self):
        return self.spin_counted.value(), self.txt_notes.text()

class MultiCurrencyPaymentDialog(QDialog):
    def __init__(self, net_to_pay_base, discount_base, currencies, manager, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Règlement de la Vente")
        self.resize(800, 550) 
        
        self.net_to_pay_base = round(float(net_to_pay_base), 2)   
        self.discount_base = discount_base       
        self.manager = manager
        self.currencies = currencies
        self.payments = {}
        self.tolerance = 10.0
        
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QTableWidget { border: none; background-color: white; selection-background-color: #f0f0f0; selection-color: #000; }
            QHeaderView::section { background-color: white; color: #7f8c8d; border: none; border-bottom: 2px solid #eee; font-weight: bold; padding: 10px; }
            QLineEdit, QDoubleSpinBox { border: 1px solid #e0e0e0; border-radius: 8px; padding: 5px; background-color: #f9f9f9; }
            QLineEdit:focus, QDoubleSpinBox:focus { border: 2px solid #3498db; background-color: white; }
        """)
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Header
        header_frame = QFrame()
        header_frame.setFixedHeight(100)
        header_frame.setStyleSheet("background-color: #2c3e50;")
        
        h_layout = QHBoxLayout(header_frame)
        h_layout.setContentsMargins(30, 0, 30, 0)
        
        lbl_title = QLabel("TOTAL À PAYER")
        lbl_title.setStyleSheet("color: #95a5a6; font-size: 14px; font-weight: bold; letter-spacing: 1px;")
        
        self.lbl_target = QLabel(f"{self.net_to_pay_base:,.2f} <span style='font-size:20px; color:#bdc3c7;'>DZD</span>")
        self.lbl_target.setStyleSheet("color: white; font-size: 42px; font-weight: 900; border: none;")
        self.lbl_target.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_target.setTextFormat(Qt.RichText)
        
        h_layout.addWidget(lbl_title)
        h_layout.addStretch()
        h_layout.addWidget(self.lbl_target)
        
        layout.addWidget(header_frame)

        # Table
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(20, 20, 20, 20)
        
        self.table = QTableWidget(len(self.currencies), 5)
        self.table.setHorizontalHeaderLabels(["DEVISE", "TAUX", "MONTANT REÇU", "", "CONTRE-VALEUR"])
        
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        
        self.table.verticalHeader().setDefaultSectionSize(65)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        
        for i, curr in enumerate(self.currencies):
            # A. Code
            lbl_code = QLabel(curr['code'])
            lbl_code.setAlignment(Qt.AlignCenter)
            lbl_code.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c3e50;")
            self.table.setCellWidget(i, 0, lbl_code)
            
            # B. Rate
            spin_rate = QDoubleSpinBox()
            spin_rate.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin_rate.setRange(0.0001, 1000000); spin_rate.setDecimals(2)
            spin_rate.setValue(float(curr['exchange_rate'] or 1.0))
            spin_rate.setAlignment(Qt.AlignCenter)
            spin_rate.setFixedWidth(80)
            spin_rate.setStyleSheet("color: #7f8c8d; background: transparent; border: 1px solid #eee;")
            
            if curr.get('is_base') or curr['code'] == 'DZD': 
                spin_rate.setEnabled(False)
                spin_rate.setStyleSheet("color: #bdc3c7; background: transparent; border: none;")
                
            spin_rate.valueChanged.connect(self.calculate_current_state)
            
            rate_cont = QWidget()
            rate_lay = QHBoxLayout(rate_cont); rate_lay.setContentsMargins(0,0,0,0); rate_lay.setAlignment(Qt.AlignCenter)
            rate_lay.addWidget(spin_rate)
            self.table.setCellWidget(i, 1, rate_cont)
            
            # C. Amount
            spin_amount = QDoubleSpinBox()
            spin_amount.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin_amount.setRange(0, 999999999); spin_amount.setDecimals(2)
            spin_amount.setAlignment(Qt.AlignCenter)
            spin_amount.setStyleSheet("""
                QDoubleSpinBox { font-size: 20px; font-weight: bold; color: #2c3e50; border: 2px solid #e0e0e0; border-radius: 10px; padding: 5px; }
                QDoubleSpinBox:focus { border: 2px solid #3498db; }
            """)
            
            if curr.get('is_base') or curr['code'] == 'DZD': 
                spin_amount.setValue(self.net_to_pay_base)
            
            spin_amount.valueChanged.connect(self.calculate_current_state)
            self.table.setCellWidget(i, 2, spin_amount)
            
            # D. Button
            btn_solder = QPushButton("◀")
            btn_solder.setToolTip("Solder avec cette devise")
            btn_solder.setCursor(Qt.PointingHandCursor)
            btn_solder.setFixedSize(40, 40)
            btn_solder.setStyleSheet("""
                QPushButton { background-color: #f1f2f6; color: #3498db; border-radius: 20px; font-weight: bold; font-size: 16px; }
                QPushButton:hover { background-color: #3498db; color: white; }
            """)
            btn_solder.clicked.connect(lambda checked, row=i: self.solder_row(row))
            
            btn_cont = QWidget()
            btn_lay = QHBoxLayout(btn_cont); btn_lay.setAlignment(Qt.AlignCenter)
            btn_lay.addWidget(btn_solder)
            self.table.setCellWidget(i, 3, btn_cont)
            
            # E. Equiv
            lbl_equiv = QLabel("0.00")
            lbl_equiv.setAlignment(Qt.AlignCenter)
            lbl_equiv.setStyleSheet("color: #95a5a6; font-size: 14px; font-weight: bold;")
            self.table.setCellWidget(i, 4, lbl_equiv)

        content_layout.addWidget(self.table)
        layout.addWidget(content_widget)

        # Footer
        bottom_frame = QFrame()
        bottom_frame.setStyleSheet("background-color: #f8f9fa; border-top: 1px solid #eee;")
        bottom_frame.setFixedHeight(100)
        
        bottom_layout = QHBoxLayout(bottom_frame)
        bottom_layout.setContentsMargins(30, 20, 30, 20)
        
        btn_cancel = QPushButton("Annuler")
        btn_cancel.setFixedSize(120, 50)
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet("background-color: white; border: 1px solid #dcdde1; color: #7f8c8d; border-radius: 8px; font-weight: bold; font-size: 14px;")
        btn_cancel.clicked.connect(self.reject)
        
        self.btn_main_action = QPushButton("Calcul...")
        self.btn_main_action.setFixedHeight(55)
        self.btn_main_action.setCursor(Qt.PointingHandCursor)
        self.btn_main_action.clicked.connect(self.handle_finish)
        self.btn_main_action.setEnabled(False)

        bottom_layout.addWidget(btn_cancel)
        bottom_layout.addSpacing(20)
        bottom_layout.addWidget(self.btn_main_action)
        
        layout.addWidget(bottom_frame)

        self.calculate_current_state()

    def _get_rate_spinbox(self, row):
        container = self.table.cellWidget(row, 1)
        spin = container.findChild(QDoubleSpinBox)
        return spin

    def solder_row(self, row_index):
        paid_others = 0.0
        for i in range(self.table.rowCount()):
            if i == row_index: continue 
            rate_spin = self._get_rate_spinbox(i)
            rate = rate_spin.value() if rate_spin else 0
            amount = self.table.cellWidget(i, 2).value()
            paid_others += (amount * rate)

        remaining_dzd = self.net_to_pay_base - paid_others
        if remaining_dzd <= 0.01:
            self.table.cellWidget(row_index, 2).setValue(0)
        else:
            rate_spin = self._get_rate_spinbox(row_index)
            current_rate = rate_spin.value() if rate_spin else 0
            if current_rate > 0:
                val = round(remaining_dzd / current_rate, 2)
                self.table.cellWidget(row_index, 2).setValue(val)
        
        self.calculate_current_state()

    def calculate_current_state(self):
        total_collected = 0.0
        self.payments = {}

        for i in range(self.table.rowCount()):
            rate_spin = self._get_rate_spinbox(i)
            rate = rate_spin.value() if rate_spin else 0
            amount = self.table.cellWidget(i, 2).value()
            equiv = round(amount * rate, 2)
            
            lbl = self.table.cellWidget(i, 4)
            lbl.setText(f"{equiv:,.2f}")
            
            if amount > 0:
                lbl.setStyleSheet("color: #2c3e50; font-weight: bold; font-size: 15px;")
                total_collected += equiv
                self.payments[self.currencies[i]['id']] = {
                    'amount': amount, 'rate': rate, 'code': self.currencies[i]['code']
                }
            else:
                lbl.setStyleSheet("color: #bdc3c7; font-size: 14px;")

        remaining = self.net_to_pay_base - total_collected
        
        if remaining > self.tolerance:
            self.btn_main_action.setText(f"Reste à payer : {remaining:,.2f} DZD")
            self.btn_main_action.setStyleSheet("background-color: #e74c3c; color: white; border-radius: 8px; font-size: 18px; font-weight: bold;")
            self.btn_main_action.setEnabled(False)
        elif remaining < -self.tolerance:
            to_return = abs(remaining)
            self.btn_main_action.setText(f"À Rendre : {to_return:,.2f} DZD (Confirmer)")
            self.btn_main_action.setStyleSheet("background-color: #f39c12; color: white; border-radius: 8px; font-size: 18px; font-weight: bold;")
            self.btn_main_action.setEnabled(True)
        else:
            self.btn_main_action.setText("✅  CONFIRMER LE PAIEMENT")
            self.btn_main_action.setStyleSheet("background-color: #27ae60; color: white; border-radius: 8px; font-size: 18px; font-weight: bold;")
            self.btn_main_action.setEnabled(True)

        return total_collected

    def handle_finish(self):
        try:
            for i in range(self.table.rowCount()):
                curr_id = self.currencies[i]['id']
                rate_spin = self._get_rate_spinbox(i)
                new_rate = rate_spin.value()
                if abs(new_rate - float(self.currencies[i]['exchange_rate'])) > 0.01:
                    self.manager.currencies.update_exchange_rate(curr_id, new_rate)
        except: pass
        self.accept()

    def get_result(self):
        return self.payments, self.calculate_current_state()

class CloseSessionDialog(QDialog):
    def __init__(self, expected_amount, current_user_role, manager, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Clôture de Caisse (Validation Requise)")
        self.resize(500, 500) # زيادة الارتفاع قليلاً
        self.expected_amount = expected_amount
        self.current_user_role = current_user_role
        self.manager = manager # نحتاج المانيجر للتحقق من كلمة السر
        self.final_count = 0.0
        self.notes = ""
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(25, 25, 25, 25)
        
        # 1. Header
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon("fa5s.user-shield", color="#d4af37").pixmap(48, 48))
        lbl_icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_icon)

        lbl_info = QLabel("Validation de fin de journée")
        lbl_info.setAlignment(Qt.AlignCenter)
        lbl_info.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c3e50;")
        layout.addWidget(lbl_info)
        
        # 2. Form
        form_frame = QFrame()
        form_frame.setStyleSheet("""
            QFrame { background-color: #f8f9fa; border-radius: 10px; border: 1px solid #e0e0e0; }
        """)
        form_layout = QFormLayout(form_frame)
        form_layout.setContentsMargins(15, 15, 15, 15)
        form_layout.setVerticalSpacing(10)
        
        # المبلغ المحسوب (مخفي)
        self.lbl_system = QLabel(f"{self.expected_amount:,.2f} DZD")
        self.lbl_system.setStyleSheet("font-weight: bold; color: #7f8c8d; font-size: 16px;")
        self.lbl_system.setVisible(False)
        
        # زر إظهار المبلغ (للمدير فقط)
        if self.current_user_role in ['Admin', 'Manager']:
            self.btn_show_expected = QPushButton("👁️ Voir le montant théorique")
            self.btn_show_expected.setCheckable(True)
            self.btn_show_expected.setFlat(True)
            self.btn_show_expected.setStyleSheet("color: #2980b9; font-weight: bold;")
            self.btn_show_expected.toggled.connect(lambda c: self.lbl_system.setVisible(c))
            form_layout.addRow("Système:", self.lbl_system)
            form_layout.addRow("", self.btn_show_expected)
        
        # المبلغ الحقيقي
        self.spin_real = QDoubleSpinBox()
        self.spin_real.setRange(-100000000, 100000000)
        self.spin_real.setDecimals(2)
        self.spin_real.setSuffix(" DZD")
        self.spin_real.setFixedHeight(40)
        self.spin_real.setStyleSheet("font-size: 20px; font-weight: bold; color: #27ae60; background-color: white; border: 1px solid #bdc3c7;")
        self.spin_real.valueChanged.connect(self.update_diff)

        self.lbl_diff = QLabel("0.00 DZD")
        self.lbl_diff.setStyleSheet("font-size: 18px; font-weight: bold; padding: 5px; color: #2c3e50;")

        self.txt_notes = QLineEdit()
        self.txt_notes.setPlaceholderText("Remarques...")
        self.txt_notes.setFixedHeight(35)

        form_layout.addRow("Physique (Compté):", self.spin_real)
        form_layout.addRow("Écart:", self.lbl_diff)
        form_layout.addRow("Note:", self.txt_notes)

        # --- [NEW] التحقق من المشرف ---
        self.supervisor_frame = QFrame()
        self.supervisor_frame.setVisible(False) # مخفي افتراضياً
        sv_layout = QVBoxLayout(self.supervisor_frame)
        sv_layout.setContentsMargins(0, 10, 0, 0)
        
        lbl_sv = QLabel("🔒 Validation Superviseur Requise:")
        lbl_sv.setStyleSheet("color: #c0392b; font-weight: bold;")
        sv_layout.addWidget(lbl_sv)
        
        self.txt_admin_pass = QLineEdit()
        self.txt_admin_pass.setEchoMode(QLineEdit.Password)
        self.txt_admin_pass.setPlaceholderText("Mot de passe Admin/Manager")
        self.txt_admin_pass.setStyleSheet("border: 1px solid #c0392b; padding: 5px;")
        sv_layout.addWidget(self.txt_admin_pass)
        
        form_layout.addRow(self.supervisor_frame)

        layout.addWidget(form_frame)

        # 3. Buttons
        btn_box = QHBoxLayout()
        btn_cancel = QPushButton("Annuler")
        btn_cancel.clicked.connect(self.reject)
        
        self.btn_confirm = QPushButton("Valider la Clôture")
        self.btn_confirm.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 10px;")
        self.btn_confirm.clicked.connect(self.validate_and_accept)
        
        btn_box.addWidget(btn_cancel)
        btn_box.addWidget(self.btn_confirm)
        layout.addLayout(btn_box)

    def update_diff(self):
        real = self.spin_real.value()
        diff = real - self.expected_amount
        
        txt = f"{diff:+,.2f} DZD"
        is_diff = abs(diff) > 10.0 # السماح بفرق بسيط جداً (10 دينار مثلاً)
        
        if diff < -0.01:
            self.lbl_diff.setStyleSheet("color: #c0392b; font-size: 18px; font-weight: bold;") 
            txt += " (Manque)"
        elif diff > 0.01:
            self.lbl_diff.setStyleSheet("color: #27ae60; font-size: 18px; font-weight: bold;") 
            txt += " (Excédent)"
        else:
            self.lbl_diff.setStyleSheet("color: #2c3e50; font-size: 18px; font-weight: bold;")
            txt += " (Correct)"
            
        self.lbl_diff.setText(txt)

        # منطق ظهور حقل المشرف
        # 1. إذا كان المستخدم ليس أدمين
        # 2. أو إذا كان هناك فرق في المال (حتى لو كان أدمين، للتنبيه)
        if self.current_user_role not in ['Admin', 'Manager']:
            self.supervisor_frame.setVisible(True)
            self.btn_confirm.setText("Valider par Superviseur")
        elif is_diff:
            # إذا كان أدمين وهناك فرق، نطلب منه التأكيد فقط (بدون باسورد إضافي لأنه هو الأدمين)
            # أو يمكننا إجباره على إعادة كتابة الباسورد للتأكيد
            self.supervisor_frame.setVisible(False) 
            self.btn_confirm.setText("Confirmer l'écart")
        else:
            self.supervisor_frame.setVisible(False)
            self.btn_confirm.setText("Clôturer")

    def validate_and_accept(self):
        # التحقق من كلمة مرور المشرف إذا كان الحقل ظاهراً
        if self.supervisor_frame.isVisible():
            pwd = self.txt_admin_pass.text()
            if not pwd:
                QMessageBox.warning(self, "Attention", "Mot de passe superviseur requis !")
                self.txt_admin_pass.setFocus()
                return
            
            # التحقق من قاعدة البيانات (هل يوجد أدمين/مدير بهذا الباسورد؟)
            if self.manager.users.verify_admin_password(pwd):
                self.accept()
            else:
                QMessageBox.critical(self, "Erreur", "Mot de passe incorrect ou droits insuffisants !")
                self.txt_admin_pass.clear()
        else:
            # إذا كان المستخدم هو المدير نفسه
            self.accept()

    def get_data(self):
        return self.spin_real.value(), self.txt_notes.text()

# ============================================================
# 3. واجهة بدء الجلسة (Session Start) - محدثة بالمنطق الجديد
# ============================================================
class SessionStartWidget(QWidget):
    def __init__(self, manager, current_user, on_session_started_callback):
        super().__init__()
        self.manager = manager
        self.current_user = current_user
        self.on_session_started = on_session_started_callback
        self.last_closing_balance = 0.0
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        
        container = QFrame()
        container.setFixedWidth(450)
        container.setStyleSheet("""
            QFrame { 
                background-color: white; 
                border-radius: 12px; 
                border: 1px solid #bdc3c7; 
                padding: 25px; 
            }
        """)
        v_layout = QVBoxLayout(container)
        v_layout.setSpacing(15)

        # الأيقونة والعنوان
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon("fa5s.cash-register", color="#2c3e50").pixmap(70, 70))
        lbl_icon.setAlignment(Qt.AlignCenter)
        v_layout.addWidget(lbl_icon)

        lbl_title = QLabel("Ouverture de Caisse")
        lbl_title.setAlignment(Qt.AlignCenter)
        lbl_title.setStyleSheet("font-size: 22px; font-weight: bold; color: #2c3e50;")
        v_layout.addWidget(lbl_title)

        lbl_user = QLabel(f"Utilisateur: {self.current_user['username']}")
        lbl_user.setAlignment(Qt.AlignCenter)
        lbl_user.setStyleSheet("color: #7f8c8d; font-size: 14px;")
        v_layout.addWidget(lbl_user)

        # --- النموذج ---
        form_layout = QFormLayout()
        form_layout.setVerticalSpacing(15)

        # اختيار الصندوق
        self.combo_registers = QComboBox()
        self.combo_registers.setFixedHeight(35)
        # ربط التغيير بدالة جلب الرصيد السابق
        self.combo_registers.currentIndexChanged.connect(self.on_register_changed)
        self.load_registers()
        
        label_reg = QLabel("Point de Vente:")
        label_reg.setStyleSheet("font-weight: bold;")
        form_layout.addRow(label_reg, self.combo_registers)

        # [NEW] عرض رصيد الإغلاق السابق
        self.lbl_last_closing = QLabel("0.00 DZD")
        self.lbl_last_closing.setStyleSheet("color: #7f8c8d; font-weight: bold; font-size: 14px;")
        form_layout.addRow("Dernière Clôture:", self.lbl_last_closing)

        # المبلغ الافتتاحي (Fond de Caisse)
        self.spin_opening = QDoubleSpinBox()
        self.spin_opening.setRange(0, 100000000)
        self.spin_opening.setDecimals(2)
        self.spin_opening.setSuffix(" DZD") # العملة الأساسية
        self.spin_opening.setFixedHeight(40)
        self.spin_opening.setStyleSheet("""
            font-size: 16px; font-weight: bold; color: #27ae60; 
            border: 1px solid #bdc3c7; border-radius: 5px; padding: 5px;
        """)
        self.spin_opening.valueChanged.connect(self.check_discrepancy)
        
        lbl_amount_title = QLabel("Fond de Caisse (Trouvé):")
        lbl_amount_title.setStyleSheet("font-weight: bold;")
        form_layout.addRow(lbl_amount_title, self.spin_opening)

        # [NEW] رسالة تحذير عند وجود فرق
        self.lbl_warning = QLabel("")
        self.lbl_warning.setWordWrap(True)
        self.lbl_warning.setStyleSheet("color: #c0392b; font-size: 12px; font-weight: bold;")
        form_layout.addRow("", self.lbl_warning)

        # ملاحظة
        self.inp_note = QLineEdit()
        self.inp_note.setPlaceholderText("Remarque (ex: Rien à signaler)")
        self.inp_note.setFixedHeight(35)
        form_layout.addRow("Note:", self.inp_note)

        v_layout.addLayout(form_layout)
        v_layout.addSpacing(10)

        # زر الفتح
        btn_open = QPushButton("OUVRIR LA SESSION")
        btn_open.setIcon(qta.icon("fa5s.lock-open", color="white"))
        btn_open.setFixedHeight(45)
        btn_open.setCursor(Qt.PointingHandCursor)
        btn_open.setStyleSheet("""
            QPushButton {
                background-color: #2980b9; color: white; 
                font-weight: bold; font-size: 14px; border-radius: 8px;
            }
            QPushButton:hover { background-color: #3498db; }
        """)
        btn_open.clicked.connect(self.open_session)
        v_layout.addWidget(btn_open)

        layout.addWidget(container)
        
        # استدعاء أولي لتحديث الرصيد
        self.on_register_changed()

    def load_registers(self):
        self.combo_registers.clear()
        try:
            registers = self.manager.treasury.get_registers()
            for reg in registers:
                self.combo_registers.addItem(f"🖥️ {reg['name']}", reg['id'])
        except: pass

    def on_register_changed(self):
        """عند تغيير الصندوق، نجلب آخر رصيد إغلاق له"""
        reg_id = self.combo_registers.currentData()
        if reg_id:
            try:
                balance = self.manager.sessions.get_last_closed_session_balance(reg_id)
                self.last_closing_balance = balance
                self.lbl_last_closing.setText(f"{balance:,.2f} DZD")
                self.spin_opening.setValue(balance) # افتراضياً نضع نفس القيمة
                self.check_discrepancy()
            except:
                self.last_closing_balance = 0.0

    def check_discrepancy(self):
        """التحقق من التطابق بين الرصيد السابق والمبلغ المدخل"""
        current = self.spin_opening.value()
        diff = current - self.last_closing_balance
        if abs(diff) > 0.01:
            self.lbl_warning.setText(f"⚠️ Attention: Écart de {diff:+,.2f} par rapport à la dernière fermeture !")
        else:
            self.lbl_warning.setText("")

    def open_session(self):
        reg_id = self.combo_registers.currentData()
        if not reg_id:
            QMessageBox.warning(self, "Attention", "Veuillez sélectionner une caisse.")
            return
        
        amount = self.spin_opening.value()
        note = self.inp_note.text().strip()
        user_id = self.current_user['id']
        
        # التحقق من النقص المالي قبل الفتح
        if amount < self.last_closing_balance:
             confirm = QMessageBox.warning(self, "Manque d'argent", 
                f"Le montant trouvé ({amount:,.2f}) est INFÉRIEUR au montant laissé ({self.last_closing_balance:,.2f}).\n"
                "Confirmez-vous qu'il manque de l'argent ?", 
                QMessageBox.Yes | QMessageBox.No)
             if confirm == QMessageBox.No: return

        try:
            sess_id = self.manager.sessions.open_session(reg_id, user_id, amount, note)
            
            if sess_id:
                self.on_session_started(sess_id, reg_id, self.combo_registers.currentText())
            else:
                QMessageBox.warning(self, "Erreur", "Impossible d'ouvrir la session (Déjà ouverte ?).")
        except Exception as e:
            QMessageBox.critical(self, "Erreur Technique", str(e))

# ============================================================
# 4. واجهة نقطة البيع (POS)
# ============================================================
class POSInterfaceWidget(QWidget):
    def __init__(self, manager, session_info, on_close_session_callback):
        super().__init__()
        self.manager = manager
        self.session_info = session_info
        self.on_close_session = on_close_session_callback
        self.cart_items = []
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        
        # --- السلة (اليسار) ---
        cart_widget = QWidget()
        cart_layout = QVBoxLayout(cart_widget)
        
        # رأس الجلسة
        header = QFrame()
        header.setStyleSheet("background-color: #ecf0f1; border-radius: 5px; padding: 5px;")

        header = QFrame()
        header.setStyleSheet("background-color: #ecf0f1; border-radius: 5px; padding: 5px;")
        h_lay = QHBoxLayout(header)
        h_lay.addWidget(QLabel(f"<b>Caisse:</b> {self.session_info['location_name']}"))
        h_lay.addStretch()
        
        # [NEW] زر الفحص Audit
        btn_audit = QPushButton(" Audit (F8)")
        btn_audit.setIcon(qta.icon("fa5s.clipboard-check", color="white"))
        btn_audit.setShortcut("F8")
        btn_audit.setStyleSheet("background-color: #e67e22; color: white; font-weight: bold; border-radius: 4px; padding: 5px 10px;")
        btn_audit.clicked.connect(self.perform_audit)
        h_lay.addWidget(btn_audit)
        
        h_lay.addSpacing(10)
        
        # زر الإغلاق القديم
        btn_close = QPushButton("Fermer Caisse", clicked=self.request_close)
        btn_close.setStyleSheet("background-color: #c0392b; color: white; border-radius: 4px; padding: 5px 10px;")
        h_lay.addWidget(btn_close)
        
        cart_layout.addWidget(header)


        h_lay = QHBoxLayout(header)
        h_lay.addWidget(QLabel(f"<b>Caisse:</b> {self.session_info['location_name']}"))
        h_lay.addStretch()
        h_lay.addWidget(QPushButton("Fermer Caisse", clicked=self.request_close))
        cart_layout.addWidget(header)

        # اختيار الزبون
        self.combo_client = QComboBox()
        self.combo_client.setFixedHeight(35)
        cart_layout.addWidget(QLabel("Client:"))
        cart_layout.addWidget(self.combo_client)

        # جدول السلة
        self.cart_table = QTableWidget(0, 4)
        self.cart_table.setHorizontalHeaderLabels(["Article", "Poids", "Prix", "Act"])
        self.cart_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        cart_layout.addWidget(self.cart_table)

        # الخصم والمجاميع
        totals_box = QGroupBox("Résumé Facture (DZD)")
        t_lay = QFormLayout(totals_box)
        
        self.lbl_total_raw = QLabel("0.00")
        
        self.spin_discount = QDoubleSpinBox()
        self.spin_discount.setRange(0, 1000000)
        self.spin_discount.setSuffix(" DA")
        self.spin_discount.setFixedHeight(35)
        self.spin_discount.valueChanged.connect(self.update_totals)
        
        self.lbl_net_to_pay = QLabel("0.00") 
        self.lbl_net_to_pay.setStyleSheet("font-size: 22px; font-weight: bold; color: #2c3e50;")
        
        t_lay.addRow("Total Brut:", self.lbl_total_raw)
        t_lay.addRow("Remise (DZD):", self.spin_discount)
        t_lay.addRow("NET À PAYER:", self.lbl_net_to_pay)
        cart_layout.addWidget(totals_box)

        # --- أزرار الدفع ---
        btn_lay = QHBoxLayout()
        btn_direct = QPushButton("PAIEMENT DZD (F10)")
        btn_direct.setShortcut("F10")
        btn_direct.setStyleSheet("background-color: #2980b9; color: white; height: 50px; font-weight: bold; border-radius: 5px;")
        btn_direct.clicked.connect(self.quick_checkout_dzd)
        
        btn_multi = QPushButton("MULTI-DEVISES (F12)")
        btn_multi.setShortcut("F12")
        btn_multi.setStyleSheet("background-color: #27ae60; color: white; height: 50px; font-weight: bold; border-radius: 5px;")
        btn_multi.clicked.connect(self.checkout)
        
        btn_lay.addWidget(btn_direct)
        btn_lay.addWidget(btn_multi)
        cart_layout.addLayout(btn_lay)

        # --- الكتالوج (اليمين) ---
        catalog_widget = QWidget()
        cat_layout = QVBoxLayout(catalog_widget)
        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 Rechercher article...")
        self.inp_search.setFixedHeight(35)
        self.inp_search.textChanged.connect(self.filter_inv)
        cat_layout.addWidget(self.inp_search)
        
        self.inv_table = QTableWidget(0, 4)
        self.inv_table.setHorizontalHeaderLabels(["Code", "Article", "Poids", "Prix"])
        self.inv_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.inv_table.doubleClicked.connect(self.add_to_cart)
        cat_layout.addWidget(self.inv_table)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(cart_widget)
        splitter.addWidget(catalog_widget)
        layout.addWidget(splitter)
        
        self.load_data()

    def perform_audit(self):
        """فتح نافذة الفحص"""
        try:
            # حساب المتوقع
            expected = self.manager.sessions.calculate_expected_balance(self.session_info['id'])
            
            # فتح النافذة
            dlg = AuditDialog(expected, self.manager, self)
            if dlg.exec():
                counted, notes = dlg.get_data()
                
                # نفترض أن المدير هو من يقوم بالفحص، نحاول جلب معرف الأدمن
                admin_user = self.manager.users.get_user_by_username("admin")
                auditor_id = admin_user['id'] if admin_user else self.session_info['user_id']
                
                # تنفيذ الفحص
                self.manager.sessions.perform_audit(self.session_info['id'], auditor_id, counted, notes)
                QMessageBox.information(self, "Succès", "Audit enregistré avec succès.")
        except Exception as e:
            QMessageBox.warning(self, "Erreur", str(e))

    def verify_session_active(self):
        """دالة حماية: تتحقق هل الجلسة لا تزال مفتوحة في قاعدة البيانات"""
        if not self.manager.sessions.is_register_open(self.session_info['location_id']):
            QMessageBox.critical(self, "Erreur Session", "Cette session est fermée ! Impossible de vendre.\nVeuillez vous reconnecter.")
            # إجبار الواجهة على الإغلاق
            self.request_close()
            return False
        return True

    def load_data(self):
        self.load_clients()
        self.load_inventory()

    def load_clients(self):
        self.combo_client.clear()
        try:
            clients = self.manager.clients.get_all_clients()
            for c in clients:
                self.combo_client.addItem(c['name'], c['id'])
        except: pass

    def load_inventory(self):
        self.inv_table.setRowCount(0)
        try:
            items = self.manager.inventory.get_inventory_items(status="Available")
            cart_ids = [x['id'] for x in self.cart_items]
            row = 0
            for item in items:
                if item['id'] in cart_ids: continue
                self.inv_table.insertRow(row)
                self.inv_table.setItem(row, 0, QTableWidgetItem(item['barcode']))
                self.inv_table.setItem(row, 1, QTableWidgetItem(item['name']))
                self.inv_table.setItem(row, 2, QTableWidgetItem(f"{float(item['weight']):.2f}"))
                self.inv_table.setItem(row, 3, QTableWidgetItem(f"{float(item['selling_price']):,.2f}"))
                self.inv_table.item(row, 0).setData(Qt.UserRole, item)
                row += 1
        except: pass

    def filter_inv(self):
        txt = self.inp_search.text().lower()
        for i in range(self.inv_table.rowCount()):
            match = txt in self.inv_table.item(i, 1).text().lower() or \
                    txt in self.inv_table.item(i, 0).text().lower()
            self.inv_table.setRowHidden(i, not match)

    def add_to_cart(self):
        row = self.inv_table.currentRow()
        if row < 0: return
        item = self.inv_table.item(row, 0).data(Qt.UserRole)
        self.cart_items.append(item)
        self.refresh_cart()
        self.load_inventory()

    def refresh_cart(self):
        self.cart_table.setRowCount(0)
        for i, item in enumerate(self.cart_items):
            self.cart_table.insertRow(i)
            self.cart_table.setItem(i, 0, QTableWidgetItem(item['name']))
            self.cart_table.setItem(i, 1, QTableWidgetItem(f"{float(item['weight']):.2f}"))
            self.cart_table.setItem(i, 2, QTableWidgetItem(f"{float(item['selling_price']):,.2f}"))
            
            btn = QPushButton(icon=qta.icon("fa5s.trash", color="#e74c3c"))
            btn.setFlat(True)
            btn.clicked.connect(lambda _, x=i: self.remove_item(x))
            self.cart_table.setCellWidget(i, 3, btn)
        self.update_totals()

    def remove_item(self, idx):
        del self.cart_items[idx]
        self.refresh_cart()
        self.load_inventory()

    def update_totals(self):
        total_brut = sum(float(item.get('selling_price') or 0) for item in self.cart_items)
        self.lbl_total_raw.setText(f"{total_brut:,.2f} DA")
        
        discount = self.spin_discount.value()
        net = max(0, total_brut - discount)
        self.lbl_net_to_pay.setText(f"{net:,.2f} DA")

    def quick_checkout_dzd(self):
        if not self.cart_items: return
        if not self.verify_session_active(): return 

        total_brut = sum(float(item.get('selling_price') or 0) for item in self.cart_items)
        discount = self.spin_discount.value()
        net = total_brut - discount
        
        confirm = QMessageBox.question(self, "Validation Rapide", 
                                       f"Encaisser {net:,.2f} DA et valider ?", 
                                       QMessageBox.Yes | QMessageBox.No)
        
        if confirm == QMessageBox.Yes:
            success, sale_id = self.manager.sales.create_sale_transaction(
                client_id=self.combo_client.currentData(),
                items=self.cart_items,
                discount=discount,
                paid_amount=net
            )
            if success:
                self.manager.cash_box.add_transaction(
                    location_id=self.session_info['location_id'],
                    currency_id=1,
                    amount=net,
                    transaction_type='SALE',
                    description=f"Vente Directe #{sale_id}",
                    session_id=self.session_info['id'],
                    related_sale_id=int(sale_id)
                )
                self.reset_pos()
                QMessageBox.information(self, "Succès", "Vente enregistrée avec succès.")

    def reset_pos(self):
        self.cart_items = []
        self.spin_discount.setValue(0)
        self.refresh_cart()
        self.load_inventory()

    def checkout(self):
        if not self.cart_items: return
        if not self.verify_session_active(): return 
        
        total_brut = sum(float(item.get('selling_price') or 0) for item in self.cart_items)
        discount = self.spin_discount.value()
        net = total_brut - discount
        
        currencies = self.manager.currencies.get_all_currencies()
        
        dlg = MultiCurrencyPaymentDialog(net, discount, currencies, self.manager, self)
        if dlg.exec():
            payments_dict, total_paid = dlg.get_result()
            
            if not self.verify_session_active(): return 

            success, sale_id = self.manager.sales.create_sale_transaction(
                client_id=self.combo_client.currentData(),
                items=self.cart_items,
                discount=discount,
                paid_amount=total_paid
            )
            
            if success:
                for curr_id, p in payments_dict.items():
                    self.manager.cash_box.add_transaction(
                        location_id=self.session_info['location_id'],
                        currency_id=curr_id,
                        amount=p['amount'],
                        transaction_type='SALE',
                        description=f"Vente #{sale_id} (Partie {p['code']})",
                        session_id=self.session_info['id'],
                        related_sale_id=int(sale_id)
                    )
                self.reset_pos()
                QMessageBox.information(self, "Succès", "Vente multi-devises validée.")

    def request_close(self):
        """طلب الإغلاق: يفتح نافذة الحساب أولاً"""
        try:
            # 1. حساب المتوقع حالياً
            expected = self.manager.sessions.calculate_expected_balance(self.session_info['id'])
            
            # 2. عرض النافذة (تمرير الرول والمانيجر)
            # [UPDATED] تمرير current_user_role و self.manager
            # نحتاج لمعرفة دور المستخدم الحالي. يمكن جلبه من self.manager إذا لم يكن متاحاً مباشرة
            # أو تمريره من SalesView
            
            # لنفترض أن SalesView مررت current_user إلى POSInterfaceWidget
            # سنحتاج لتعديل بسيط في POSInterfaceWidget init لاستلام المستخدم
            
            current_role = "Sales" # افتراضي
            # سنقوم بجلب الدور الحقيقي عبر استعلام بسيط أو تمريره
            user_data = self.manager.users.get_user_by_id(self.session_info['user_id'])
            if user_data:
                current_role = user_data['role']

            dlg = CloseSessionDialog(expected, current_role, self.manager, self)
            
            if dlg.exec():
                real_count, notes = dlg.get_data()
                self.on_close_session(self.session_info['id'], real_count, notes)
                
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur lors de la clôture: {e}")

# ============================================================
# 5. الواجهة الرئيسية (Main Container)
# ============================================================
class SalesView(QWidget):
    def __init__(self, manager, current_user):
        super().__init__()
        self.manager = manager
        self.current_user = current_user
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack)
        
        # الشاشة الأولى: بدء الجلسة
        self.start_widget = SessionStartWidget(self.manager, self.current_user, self.on_start)
        self.stack.addWidget(self.start_widget)
        
        QTimer.singleShot(100, self.check_session)

    def check_session(self):
        active_session = self.manager.sessions.get_active_session_by_user(self.current_user['id'])
        if active_session:
            self.on_start(
                active_session['id'], 
                active_session['location_id'], 
                active_session['location_name']
            )
        else:
            self.stack.setCurrentIndex(0)

    def on_start(self, sess_id, loc_id, loc_name):
        # تنظيف أي واجهة بيع قديمة
        while self.stack.count() > 1:
            widget = self.stack.widget(1)
            self.stack.removeWidget(widget)
            widget.deleteLater()

        info = {
            'id': sess_id, 
            'location_id': loc_id, 
            'location_name': loc_name,
            'user_id': self.current_user['id']  # <--- AJOUT IMPORTANT
        }

        pos_widget = POSInterfaceWidget(self.manager, info, self.on_close)
        self.stack.addWidget(pos_widget)
        self.stack.setCurrentIndex(1)

    def on_close(self, sess_id, real_count=0.0, notes=""):
        """غلق الجلسة مع المطابقة"""
        # 1. تنفيذ الغلق مع تسجيل الفرق
        success = self.manager.sessions.close_session_with_reconciliation(
            sess_id, 
            self.current_user['id'], 
            real_count, 
            notes
        )
        
        if success:
            # 2. العودة للشاشة الرئيسية
            self.stack.setCurrentIndex(0)
            
            # 3. حذف واجهة البيع من الذاكرة
            if self.stack.count() > 1:
                widget = self.stack.widget(1)
                self.stack.removeWidget(widget)
                widget.deleteLater()
            
            QMessageBox.information(self, "Clôture", "Session fermée avec succès.")
        else:
            QMessageBox.warning(self, "Erreur", "Erreur lors de la fermeture de la session.")