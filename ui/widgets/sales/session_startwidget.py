# ui/widgets/sales/session_startwidget.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit, 
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QFrame,
    QAbstractSpinBox, QApplication
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
import qtawesome as qta

# 🟢 استدعاء لوحة المفاتيح الافتراضية
from ui.deferred_loading import defer_initial_load

class SessionStartWidget(QWidget):
    def __init__(self, manager, current_user, on_session_started_callback):
        super().__init__()
        self.manager = manager
        self.current_user = current_user
        self.on_session_started = on_session_started_callback
        
        self.real_finance_balance = 0.0 
        self.vkb = None 
        
        self.init_ui()

    def init_ui(self):
        # --- التخطيط الرئيسي ---
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        self.main_layout.setContentsMargins(0, 40, 0, 20)
        
        # --- البطاقة الرئيسية (بدون إطارات مزعجة، مجرد خلفية بيضاء نقية) ---
        self.container = QFrame()
        self.container.setFixedWidth(500)
        self.container.setStyleSheet("""
            QFrame { 
                background-color: #ffffff; 
                border-radius: 16px; 
                border: 1px solid #f1f2f6; 
            }
        """)
        
        self.v_layout = QVBoxLayout(self.container)
        self.v_layout.setContentsMargins(40, 40, 40, 40)
        self.v_layout.setSpacing(20)

        # ==========================================
        # 🟢 القسم العلوي (الترحيب)
        # ==========================================
        self.header_widget = QWidget()
        header_layout = QVBoxLayout(self.header_widget)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(8)

        self.lbl_icon = QLabel()
        self.lbl_icon.setPixmap(qta.icon("fa5s.door-open", color="#3498db").pixmap(60, 60))
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        self.lbl_icon.setStyleSheet("border: none;")
        header_layout.addWidget(self.lbl_icon)

        self.lbl_title = QLabel("Ouverture de Caisse")
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setStyleSheet("font-size: 24px; font-weight: 900; color: #2c3e50; border: none;")
        header_layout.addWidget(self.lbl_title)

        self.lbl_user = QLabel(f"Bonjour, {self.current_user['username']}")
        self.lbl_user.setAlignment(Qt.AlignCenter)
        self.lbl_user.setStyleSheet("color: #95a5a6; font-size: 15px; font-weight: bold; border: none;")
        header_layout.addWidget(self.lbl_user)

        self.v_layout.addWidget(self.header_widget)

        # ==========================================
        # 🟢 قسم الحقول (تصميم Flat عصري بدون إطارات قوية)
        # ==========================================
        self.form_widget = QWidget()
        self.form_widget.setStyleSheet("border: none;") # إزالة أي إطارات موروثة
        form_layout = QVBoxLayout(self.form_widget)
        form_layout.setContentsMargins(0, 0, 0, 0)
        form_layout.setSpacing(15)
        
        lbl_style = "font-size: 14px; font-weight: bold; color: #7f8c8d; border: none;"

        # --- حقل اختيار الصندوق ---
        lbl_reg = QLabel("Point de Vente"); lbl_reg.setStyleSheet(lbl_style)
        form_layout.addWidget(lbl_reg)
        
        self.combo_registers = QComboBox()
        self.combo_registers.setFixedHeight(50)
        self.combo_registers.setStyleSheet("""
            QComboBox {
                background-color: #f8f9fa; border: none; border-radius: 8px; 
                padding: 10px; font-size: 16px; font-weight: bold; color: #2c3e50;
            }
            QComboBox::drop-down { border: none; }
        """)
        self.combo_registers.currentIndexChanged.connect(self.on_register_changed)
        form_layout.addWidget(self.combo_registers)

        # --- الرصيد الفعلي (نصي) ---
        bal_layout = QHBoxLayout()
        lbl_bal = QLabel("Solde Théorique (Finance)"); lbl_bal.setStyleSheet(lbl_style)
        self.lbl_real_balance = QLabel("0.00 DZD")
        self.lbl_real_balance.setStyleSheet("color: #e67e22; font-weight: 900; font-size: 16px; border: none;")
        self.lbl_real_balance.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        
        bal_layout.addWidget(lbl_bal)
        bal_layout.addWidget(self.lbl_real_balance)
        form_layout.addLayout(bal_layout)

        # --- حقل إدخال المبلغ (خلفية خضراء فاتحة ناعمة) ---
        lbl_amount = QLabel("Montant Trouvé dans le tiroir"); lbl_amount.setStyleSheet(lbl_style)
        form_layout.addWidget(lbl_amount)
        
        self.spin_opening = QDoubleSpinBox()
        self.spin_opening.setRange(0, 100000000)
        self.spin_opening.setDecimals(2)
        self.spin_opening.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_opening.setSuffix(" DA") 
        self.spin_opening.setFixedHeight(55)
        self.spin_opening.setAlignment(Qt.AlignCenter)
        self.spin_opening.setStyleSheet("""
            QDoubleSpinBox {
                font-size: 22px; font-weight: 900; color: #27ae60; 
                background-color: #e8f8f5; border: none; border-radius: 8px;
            }
            QDoubleSpinBox:focus { background-color: #d1f2eb; }
        """)
        self.spin_opening.valueChanged.connect(self.check_discrepancy)
        form_layout.addWidget(self.spin_opening)
        
        # --- التنبيه ---
        self.lbl_warning = QLabel("")
        self.lbl_warning.setWordWrap(True)
        self.lbl_warning.setStyleSheet("color: #c0392b; font-size: 13px; font-weight: bold; border: none;")
        self.lbl_warning.hide() 
        form_layout.addWidget(self.lbl_warning)

        # --- حقل الملاحظة (خلفية رمادية ناعمة) ---
        self.inp_note = QLineEdit()
        self.inp_note.setPlaceholderText("Ajouter une note (Optionnel)...")
        self.inp_note.setFixedHeight(50)
        self.inp_note.setStyleSheet("""
            QLineEdit { 
                font-size: 15px; padding: 10px; background-color: #f8f9fa; 
                border: none; border-radius: 8px; color: #2c3e50;
            }
            QLineEdit:focus { background-color: #f1f3f5; border: 1px solid #3498db; }
        """)
        form_layout.addWidget(self.inp_note)

        self.v_layout.addWidget(self.form_widget)
        self.v_layout.addSpacing(10)

        # ==========================================
        # 🟢 4. الأزرار السفلية (بدون حواف حادة)
        # ==========================================
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        btn_kb = QPushButton("⌨️")
        btn_kb.setToolTip("Ouvrir le Clavier")
        btn_kb.setFixedWidth(60)
        btn_kb.setFixedHeight(55)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("""
            QPushButton { background-color: #ecf0f1; color: #2c3e50; font-size: 22px; border-radius: 8px; border: none; }
            QPushButton:hover { background-color: #dfe6e9; }
        """)
        btn_kb.clicked.connect(self.show_virtual_keyboard)
        
        btn_open = QPushButton("Démarrer la Session")
        btn_open.setFixedHeight(55)
        btn_open.setCursor(Qt.PointingHandCursor)
        btn_open.setStyleSheet("""
            QPushButton { background-color: #2c3e50; color: white; font-weight: bold; font-size: 16px; border-radius: 8px; border: none; }
            QPushButton:hover { background-color: #34495e; }
        """)
        btn_open.clicked.connect(self.open_session)

        btn_layout.addWidget(btn_kb)
        btn_layout.addWidget(btn_open, stretch=1)

        self.v_layout.addLayout(btn_layout)
        self.main_layout.addWidget(self.container)
        
        defer_initial_load(self, self.refresh_data)

    def refresh_data(self):
        self.load_registers()

    # ============================================================
    # 🟢 التحكم الذكي في الواجهة عند استدعاء الكيبورد
    # ============================================================
    def show_virtual_keyboard(self):
        self.header_widget.hide()
        self.main_layout.setContentsMargins(0, 10, 0, 0)
        self.v_layout.setContentsMargins(30, 20, 30, 20)
        
        if not self.vkb:
            from ui.tools.virtual_keyboard import VirtualKeyboardDialog

            self.vkb = VirtualKeyboardDialog(self.window())
            self.vkb.finished.connect(self.restore_layout)
        
        self.vkb.show()
        self.vkb.raise_()

    def restore_layout(self):
        self.header_widget.show()
        self.main_layout.setContentsMargins(0, 40, 0, 20)
        self.v_layout.setContentsMargins(40, 40, 40, 40)

    def close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    # ============================================================
    # وظائف النظام والبيانات
    # ============================================================
    def load_registers(self):
        self.combo_registers.blockSignals(True)
        self.combo_registers.clear()
        try:
            registers = self.manager.treasury.get_registers()
            for reg in registers:
                self.combo_registers.addItem(f"{reg['name']}", reg['id'])
        except: pass
        self.combo_registers.blockSignals(False)
        self.on_register_changed()

    def on_register_changed(self):
        reg_id = self.combo_registers.currentData()
        if reg_id:
            try:
                balance = self.manager.cash_box.get_balance(location_id=reg_id, currency_id=1)
                self.real_finance_balance = balance
                
                if hasattr(self, 'lbl_real_balance'):
                    self.lbl_real_balance.setText(f"{balance:,.2f} DZD")
                    
                self.spin_opening.blockSignals(True)
                self.spin_opening.setValue(balance) 
                self.spin_opening.blockSignals(False)
                
                self.check_discrepancy()
            except Exception as e:
                self.real_finance_balance = 0.0
                if hasattr(self, 'lbl_real_balance'):
                    self.lbl_real_balance.setText("0.00 DZD")
                    self.spin_opening.setValue(0.0)

    def check_discrepancy(self):
        current = self.spin_opening.value()
        diff = current - self.real_finance_balance
        if abs(diff) > 0.01:
            self.lbl_warning.setText(f"⚠️ Écart détecté : {diff:+,.2f} DA")
            self.lbl_warning.show()
        else:
            self.lbl_warning.hide()

    def open_session(self):
        reg_id = self.combo_registers.currentData()
        if not reg_id:
            QMessageBox.warning(self, "Attention", "Veuillez sélectionner une caisse.")
            return
        
        amount = self.spin_opening.value()
        note = self.inp_note.text().strip()
        user_id = self.current_user['id']
        
        if amount < self.real_finance_balance:
             self.close_keyboard()
             confirm = QMessageBox.warning(self, "Manque d'argent", 
                f"Le montant trouvé ({amount:,.2f} DA) est INFÉRIEUR au solde officiel ({self.real_finance_balance:,.2f} DA).\\n\\n"
                "Confirmez-vous l'ouverture avec ce manque ?", 
                QMessageBox.Yes | QMessageBox.No)
             if confirm == QMessageBox.No: return

        try:
            sess_id = self.manager.sessions.open_session(reg_id, user_id, amount, note)
            
            if sess_id:
                self.close_keyboard()
                self.on_session_started(sess_id, reg_id, self.combo_registers.currentText())
            else:
                QMessageBox.warning(self, "Erreur", "Impossible d'ouvrir la session.")
        except Exception as e:
            QMessageBox.critical(self, "Erreur Technique", str(e))

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, 'inp_note'):
            self.inp_note.clear()
        if hasattr(self, 'combo_registers') and self.combo_registers.count() > 0:
            self.on_register_changed()
