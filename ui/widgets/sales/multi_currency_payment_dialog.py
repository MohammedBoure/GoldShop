# ui/widgets/sales/multi_currency_payment_dialog.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QHeaderView, 
    QPushButton, QLabel, QFrame, QDialog, QAbstractSpinBox, QDoubleSpinBox,
    QApplication, QMessageBox  
)
from PySide6.QtCore import Qt
from typing import Dict, Tuple

from ui.tools.virtual_keyboard import VirtualKeyboardDialog

class MultiCurrencyPaymentDialog(QDialog):
    def __init__(self, net_to_pay_base, discount_base, currencies, manager, client_id=1, cart_items=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Règlement de la Vente")
        self.resize(850, 550) 
        
        self.net_to_pay_base = round(float(net_to_pay_base), 2)   
        self.discount_base = discount_base       
        self.manager = manager
        self.currencies = currencies
        self.client_id = client_id
        self.cart_items = cart_items or []
        self.payments = {}
        self.total_paid_dzd = 0.0
        self.extra_discount_dzd = 0.0
        self.tolerance = 10.0
        
        # 🟢 متغير لتتبع ما إذا تم الضغط على زر التصفية بدون باقي
        self.is_forced_paid = False
        
        self.vkb = None

        self.total_weight = sum(float(item.get('weight') or item.get('sold_weight') or 0) for item in self.cart_items)
        self.global_gold_rate = (self.net_to_pay_base / self.total_weight) if self.total_weight > 0 else 1
        
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QTableWidget { border: none; background-color: white; selection-background-color: #f0f0f0; }
            QHeaderView::section { background-color: white; color: #7f8c8d; border: none; border-bottom: 2px solid #eee; font-weight: bold; padding: 10px; }
            QDoubleSpinBox { border: 1px solid #e0e0e0; border-radius: 8px; padding: 5px; background-color: #f9f9f9; }
            QDoubleSpinBox:focus { border: 2px solid #3498db; background-color: white; }
        """)
        
        self.init_ui()

    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        y = 0  
        self.move(x, y)

    def show_virtual_keyboard(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def close_keyboard(self):
        if self.vkb and self.vkb.isVisible():
            self.vkb.close()

    def accept(self):
        self.close_keyboard()
        super().accept()

    def reject(self):
        self.close_keyboard()
        super().reject()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)
        
        header_frame = QFrame()
        header_frame.setFixedHeight(120)
        header_frame.setStyleSheet("background-color: #2c3e50;")
        
        h_layout = QHBoxLayout(header_frame)
        h_layout.setContentsMargins(30, 10, 30, 10)
        
        lbl_title = QLabel("TOTAL À PAYER")
        lbl_title.setStyleSheet("color: #95a5a6; font-size: 14px; font-weight: bold;")
        
        right_vbox = QVBoxLayout()
        right_vbox.setSpacing(5)
        
        self.lbl_target = QLabel(f"{self.net_to_pay_base:,.2f} <span style='font-size:20px; color:#bdc3c7;'>DZD</span>")
        self.lbl_target.setStyleSheet("color: white; font-size: 42px; font-weight: 900; border: none;")
        self.lbl_target.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_target.setTextFormat(Qt.RichText)
        
        self.lbl_weight_info = QLabel("")
        self.lbl_weight_info.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        
        right_vbox.addWidget(self.lbl_target)
        right_vbox.addWidget(self.lbl_weight_info)
        
        h_layout.addWidget(lbl_title, alignment=Qt.AlignTop)
        h_layout.addStretch()
        h_layout.addLayout(right_vbox)
        layout.addWidget(header_frame)

        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(20, 20, 20, 20)
        
        self.table = QTableWidget(len(self.currencies), 6)
        self.table.setHorizontalHeaderLabels(["DEVISE", "TAUX", "MONTANT REÇU", "REMISE", "", "CONTRE-VALEUR"])
        
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        
        self.table.verticalHeader().setDefaultSectionSize(65)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        
        for i, curr in enumerate(self.currencies):
            lbl_code = QLabel(curr['code'])
            lbl_code.setAlignment(Qt.AlignCenter)
            lbl_code.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c3e50;")
            self.table.setCellWidget(i, 0, lbl_code)
            
            spin_rate = QDoubleSpinBox()
            spin_rate.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin_rate.setRange(0.0001, 1000000)
            spin_rate.setDecimals(2)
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
            
            spin_amount = QDoubleSpinBox()
            spin_amount.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin_amount.setRange(0, 999999999)
            spin_amount.setDecimals(3) 
            spin_amount.setAlignment(Qt.AlignCenter)
            spin_amount.setStyleSheet("""
                QDoubleSpinBox { font-size: 20px; font-weight: bold; color: #2c3e50; border: 2px solid #e0e0e0; border-radius: 10px; padding: 5px; }
                QDoubleSpinBox:focus { border: 2px solid #3498db; }
            """)
            
            if curr.get('is_base') or curr['code'] == 'DZD': 
                spin_amount.setValue(self.net_to_pay_base)
            
            spin_amount.valueChanged.connect(self.calculate_current_state)
            self.table.setCellWidget(i, 2, spin_amount)
            
            spin_discount = QDoubleSpinBox()
            spin_discount.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin_discount.setRange(0, 999999999)
            spin_discount.setDecimals(3)
            spin_discount.setAlignment(Qt.AlignCenter)
            spin_discount.setStyleSheet("""
                QDoubleSpinBox { font-size: 18px; font-weight: bold; color: #e67e22; border: 2px dashed #f39c12; border-radius: 10px; padding: 5px; }
                QDoubleSpinBox:focus { border: 2px solid #e67e22; background-color: #fdf2e9; }
            """)
            spin_discount.valueChanged.connect(self.calculate_current_state)
            self.table.setCellWidget(i, 3, spin_discount)
            
            btn_solder = QPushButton("◀")
            btn_solder.setToolTip("Solder avec cette devise")
            btn_solder.setCursor(Qt.PointingHandCursor)
            btn_solder.setFixedSize(40, 40)
            btn_solder.setStyleSheet("""
                QPushButton { background-color: #f1f2f6; color: #3498db; border-radius: 20px; font-weight: bold; font-size: 16px; }
                QPushButton:hover { background-color: #3498db; color: white; }
            """)
            btn_solder.clicked.connect(lambda checked=False, row=i: self.solder_row(row))
            
            btn_cont = QWidget()
            btn_lay = QHBoxLayout(btn_cont); btn_lay.setAlignment(Qt.AlignCenter)
            btn_lay.addWidget(btn_solder)
            self.table.setCellWidget(i, 4, btn_cont)
            
            lbl_equiv = QLabel("0.00")
            lbl_equiv.setAlignment(Qt.AlignCenter)
            lbl_equiv.setStyleSheet("color: #95a5a6; font-size: 14px; font-weight: bold;")
            self.table.setCellWidget(i, 5, lbl_equiv)

        content_layout.addWidget(self.table)
        layout.addWidget(content_widget)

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
        
        btn_kb = QPushButton("⌨️ Clavier")
        btn_kb.setFixedSize(120, 50)
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("background-color: #34495e; color: white; border-radius: 8px; font-weight: bold; font-size: 16px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)

        # 🟢 الزر الجديد لتصفية الفاتورة كلياً وإلغاء الدين عبر إضافته كتخفيض إضافي
        self.btn_force_paid = QPushButton("Liquider sans Reste\n(Le reste = Remise)")
        self.btn_force_paid.setFixedHeight(55)
        self.btn_force_paid.setCursor(Qt.PointingHandCursor)
        self.btn_force_paid.setStyleSheet("background-color: #8e44ad; color: white; border-radius: 8px; font-size: 14px; font-weight: bold;")
        self.btn_force_paid.clicked.connect(self.handle_force_paid)
        self.btn_force_paid.hide()
        
        self.btn_main_action = QPushButton("Calcul...")
        self.btn_main_action.setFixedHeight(55)
        self.btn_main_action.setCursor(Qt.PointingHandCursor)
        self.btn_main_action.clicked.connect(self.handle_finish)
        self.btn_main_action.setEnabled(False)

        bottom_layout.addWidget(btn_cancel)
        bottom_layout.addWidget(btn_kb) 
        bottom_layout.addStretch() # دفع الأزرار إلى اليمين
        bottom_layout.addWidget(self.btn_force_paid) # إضافة الزر
        bottom_layout.addWidget(self.btn_main_action)
        
        layout.addWidget(bottom_frame)
        self.calculate_current_state()

    def _get_rate_spinbox(self, row):
        container = self.table.cellWidget(row, 1)
        return container.findChild(QDoubleSpinBox)

    def solder_row(self, row_index):
        paid_others = 0.0
        for i in range(self.table.rowCount()):
            if i == row_index: continue 
            rate_spin = self._get_rate_spinbox(i)
            rate = rate_spin.value() if rate_spin else 0
            amount = self.table.cellWidget(i, 2).value()
            discount = self.table.cellWidget(i, 3).value()
            paid_others += ((amount + discount) * rate)

        remaining_dzd = self.net_to_pay_base - paid_others
        if remaining_dzd <= 0.01:
            self.table.cellWidget(row_index, 2).setValue(0)
        else:
            rate_spin = self._get_rate_spinbox(row_index)
            current_rate = rate_spin.value() if rate_spin else 0
            if current_rate > 0:
                current_discount = self.table.cellWidget(row_index, 3).value()
                val = round((remaining_dzd / current_rate) - current_discount, 3)
                if val < 0: val = 0
                self.table.cellWidget(row_index, 2).setValue(val)
        
        self.calculate_current_state()

    def calculate_current_state(self):
        total_collected = 0.0
        self.payments = {}
        self.total_paid_dzd = 0.0
        self.extra_discount_dzd = 0.0

        for i in range(self.table.rowCount()):
            rate_spin = self._get_rate_spinbox(i)
            rate = rate_spin.value() if rate_spin else 0
            amount = self.table.cellWidget(i, 2).value()
            discount = self.table.cellWidget(i, 3).value()
            
            equiv_amount = amount * rate
            equiv_discount = discount * rate
            equiv_total = equiv_amount + equiv_discount
            
            lbl = self.table.cellWidget(i, 5)
            lbl.setText(f"{equiv_total:,.2f}")
            
            if amount > 0 or discount > 0:
                lbl.setStyleSheet("color: #2c3e50; font-weight: bold; font-size: 15px;")
                total_collected += equiv_total
                self.total_paid_dzd += equiv_amount
                self.extra_discount_dzd += equiv_discount
                
                if amount > 0:
                    self.payments[self.currencies[i]['id']] = {
                        'amount': amount, 'rate': rate, 'code': self.currencies[i]['code']
                    }
            else:
                lbl.setStyleSheet("color: #bdc3c7; font-size: 14px;")

        remaining = self.net_to_pay_base - total_collected
        rem_grams = 0.0
        
        if self.total_weight > 0:
            if remaining <= self.tolerance:
                self.lbl_weight_info.setText("✅ Payé en totalité")
                self.lbl_weight_info.setStyleSheet("color: #2ecc71; font-size: 14px; font-weight: bold;")
            else:
                rem_grams = remaining / self.global_gold_rate if self.global_gold_rate > 0 else 0
                self.lbl_weight_info.setText(f"⚠️ Reste (Réservé) : {rem_grams:.3f} g")
                self.lbl_weight_info.setStyleSheet("color: #e74c3c; font-size: 14px; font-weight: bold;")
        else:
            self.lbl_weight_info.setText("")

        if hasattr(self, 'btn_main_action'):
            # 🟢 إذا كان المبلغ المدفوع ناقصاً (يوجد باقي للزبون)
            if remaining > self.tolerance:
                if self.total_weight > 0:
                    self.btn_main_action.setText(f"Valider (Acompte - Reste: {rem_grams:.3f} g)")
                else:
                    self.btn_main_action.setText(f"Paiement Partiel (Acompte)")
                    
                self.btn_main_action.setStyleSheet("background-color: #f39c12; color: white; border-radius: 8px; font-size: 15px; font-weight: bold;")
                self.btn_main_action.setEnabled(True) 
                
                # إظهار الزر البنفسجي وتحديث النص بداخله
                self.btn_force_paid.setText(f"Liquider sans Reste\n(+{remaining:,.0f} DA Remise)")
                self.btn_force_paid.show()

            # 🟢 إذا كان المبلغ المدفوع زائداً (يجب إرجاع الصرف للزبون)
            elif remaining < -self.tolerance:
                to_return = abs(remaining)
                self.btn_main_action.setText(f"À Rendre : {to_return:,.2f} DA (Confirmer)")
                self.btn_main_action.setStyleSheet("background-color: #2980b9; color: white; border-radius: 8px; font-size: 16px; font-weight: bold;")
                self.btn_main_action.setEnabled(True)
                self.btn_force_paid.hide()

            # 🟢 إذا كان المبلغ مطابقاً تماماً (مدفوعة بالكامل)
            else:
                self.btn_main_action.setText("✅  CONFIRMER LE PAIEMENT")
                self.btn_main_action.setStyleSheet("background-color: #27ae60; color: white; border-radius: 8px; font-size: 18px; font-weight: bold;")
                self.btn_main_action.setEnabled(True)
                self.btn_force_paid.hide()

        return total_collected

    def handle_finish(self):
        reply = QMessageBox.question(self, "Confirmation du Paiement", 
                                     "Voulez-vous vraiment valider et enregistrer ce paiement ?", 
                                     QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.No:
            self.is_forced_paid = False 
            return

        try:
            for i in range(self.table.rowCount()):
                curr_id = self.currencies[i]['id']
                rate_spin = self._get_rate_spinbox(i)
                if rate_spin:
                    new_rate = rate_spin.value()
                    old_rate = float(self.currencies[i].get('exchange_rate', 1.0))
                    # حفظ سعر الصرف الجديد إذا تم تغييره
                    if abs(new_rate - old_rate) > 0.001:
                        self.manager.currencies.update_exchange_rate(curr_id, new_rate)
        except Exception as e:
            print(f"Erreur lors de la sauvegarde du taux: {e}")
            
        self.accept()

    def handle_force_paid(self):
        self.is_forced_paid = True
        self.handle_finish()
        
    def get_result(self) -> Tuple[Dict, float, float]:
        self.calculate_current_state()
        
        # 🟢 إذا تم الضغط على زر التصفية، نضيف الباقي المطلوب كـ "تخفيض إضافي (Remise)"
        if getattr(self, 'is_forced_paid', False):
            remaining = self.net_to_pay_base - (self.total_paid_dzd + self.extra_discount_dzd)
            if remaining > 0:
                self.extra_discount_dzd += remaining
                
        return self.payments, self.total_paid_dzd, self.extra_discount_dzd