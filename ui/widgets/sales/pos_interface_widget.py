# ui/widgets/sales/pos_interface_widget.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QLabel, QFrame, QGridLayout, QDialog, QAbstractItemView,
    QSizePolicy, QCompleter, QDoubleSpinBox, QComboBox, QScroller, QAbstractSpinBox,
    QApplication
)
from PySide6.QtCore import Qt, QTimer, QEvent, QStringListModel, QSize ,QUrl,QMarginsF
from PySide6.QtGui import QFont, QIcon, QColor, QTextDocument, QDesktopServices, QPageSize,QPageLayout
import qtawesome as qta
import json
import os
from datetime import datetime
from PySide6.QtPrintSupport import QPrinter
import ctypes
import platform

from .audit_dialog import AuditDialog
from .multi_currency_payment_dialog import MultiCurrencyPaymentDialog
from .close_session_dialog import CloseSessionDialog
from .client_selection_dialog import ClientSelectionDialog 
from ui.tools.virtual_numpad import VirtualNumpad 
from ui.tools.invoice_generator import generate_invoice_pdf
from .daily_sales_dialog import DailySalesDialog


class QuickDebtPaymentDialog(QDialog):
    def __init__(self, client_data, manager, session_info, parent=None):
        super().__init__(parent)
        self.client = client_data
        self.manager = manager
        self.session_info = session_info
        
        self.setWindowTitle(f"Régler les Dettes : {self.client['name']}")
        self.setFixedSize(500, 420)
        self.setStyleSheet("QDialog { background-color: white; }")
        
        self.debts = [b for b in self.client.get('balances', []) if float(b.get('balance') or 0) < -0.001]
        self.currencies = self.manager.currencies.get_all_currencies()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # عنوان النافذة
        lbl_title = QLabel(f"Règlement pour: {self.client['name']}")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c3e50; margin-bottom: 10px;")
        lbl_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_title)

        form_layout = QFormLayout()
        form_layout.setSpacing(15)

        style = "font-size: 16px; font-weight: bold; padding: 5px; border: 2px solid #bdc3c7; border-radius: 6px;"

        # 1. اختيار الدين
        self.combo_debt = QComboBox()
        self.combo_debt.setStyleSheet(style)
        for d in self.debts:
            sym = d.get('symbol', '')
            bal = abs(float(d.get('balance', 0)))
            self.combo_debt.addItem(f"{bal:,.2f} {sym}", d)
        self.combo_debt.currentIndexChanged.connect(self.on_debt_changed)

        # 2. طريقة الدفع
        self.combo_payment_method = QComboBox()
        self.combo_payment_method.setStyleSheet(style)
        for c in self.currencies:
            self.combo_payment_method.addItem(f"{c['name']} ({c['code']})", c)
        self.combo_payment_method.currentIndexChanged.connect(self.on_payment_method_changed)

        # 3. سعر الصرف (يظهر فقط عند دفع ذهب بالدينار)
        self.lbl_rate = QLabel("Taux (DA/g):")
        self.lbl_rate.setStyleSheet("font-weight: bold; color: #e67e22;")
        self.spin_rate = QDoubleSpinBox()
        self.spin_rate.setRange(0.01, 1000000)
        self.spin_rate.setDecimals(2)
        self.spin_rate.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_rate.setStyleSheet(style + " border-color: #e67e22;")
        self.spin_rate.valueChanged.connect(self.update_summary)
        
        self.lbl_rate.hide()
        self.spin_rate.hide()

        # 4. المبلغ المدفوع
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 100000000)
        self.spin_amount.setDecimals(3)
        self.spin_amount.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_amount.setStyleSheet(style + " border-color: #27ae60; color: #27ae60;")
        self.spin_amount.valueChanged.connect(self.update_summary)

        # 5. التخفيض (Remise)
        self.spin_remise = QDoubleSpinBox()
        self.spin_remise.setRange(0, 100000000)
        self.spin_remise.setDecimals(3)
        self.spin_remise.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin_remise.setStyleSheet(style)
        self.spin_remise.valueChanged.connect(self.update_summary)

        form_layout.addRow("Dette à régler:", self.combo_debt)
        form_layout.addRow("Mode de paiement:", self.combo_payment_method)
        form_layout.addRow(self.lbl_rate, self.spin_rate)
        form_layout.addRow("Montant versé:", self.spin_amount)
        form_layout.addRow("Remise accordée:", self.spin_remise)

        layout.addLayout(form_layout)

        # ملخص العملية
        self.lbl_summary = QLabel("Veuillez saisir un montant.")
        self.lbl_summary.setStyleSheet("font-size: 14px; font-weight: bold; color: #2980b9; padding: 10px; background-color: #ebf5fb; border-radius: 6px; border: 1px dashed #3498db;")
        self.lbl_summary.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_summary)

        layout.addStretch()

        # الأزرار
        btn_layout = QHBoxLayout()
        btn_cancel = QPushButton(" Annuler")
        btn_cancel.setIcon(qta.icon("fa5s.times", color="white"))
        btn_cancel.setStyleSheet("background-color: #e74c3c; color: white; font-weight: bold; font-size: 15px; padding: 10px; border-radius: 6px;")
        btn_cancel.clicked.connect(self.reject)

        btn_valider = QPushButton(" Valider le Paiement")
        btn_valider.setIcon(qta.icon("fa5s.check", color="white"))
        btn_valider.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 15px; padding: 10px; border-radius: 6px;")
        btn_valider.clicked.connect(self.process_payment)

        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_valider)
        
        layout.addLayout(btn_layout)

        if self.debts:
            self.on_debt_changed()

    def on_debt_changed(self):
        debt_data = self.combo_debt.currentData()
        if not debt_data: return
        if debt_data['code'] == 'DZD':
            idx = self.combo_payment_method.findText("Dinar Algérien (DZD)", Qt.MatchContains)
            if idx >= 0: self.combo_payment_method.setCurrentIndex(idx)
        self.on_payment_method_changed()

    def on_payment_method_changed(self):
        debt_data = self.combo_debt.currentData()
        pay_method = self.combo_payment_method.currentData()
        if not debt_data or not pay_method: return
        
        if debt_data['currency_id'] != pay_method['id'] and debt_data['code'] in ['OR', 'ARG'] and pay_method['code'] == 'DZD':
            self.lbl_rate.show()
            self.spin_rate.show()
            gold_curr = next((c for c in self.currencies if c['id'] == debt_data['currency_id']), None)
            if gold_curr:
                self.spin_rate.setValue(float(gold_curr.get('exchange_rate') or 10000))
        else:
            self.lbl_rate.hide()
            self.spin_rate.hide()
        self.update_summary()

    def update_summary(self):
        debt_data = self.combo_debt.currentData()
        pay_method = self.combo_payment_method.currentData()
        if not debt_data or not pay_method: return
        
        amt_given = self.spin_amount.value()
        remise_given = self.spin_remise.value()
        
        if debt_data['currency_id'] == pay_method['id']:
            total_effect = amt_given + remise_given
            self.lbl_summary.setText(f"La dette sera réduite de : {total_effect:.3f} {debt_data['symbol']}")
        elif debt_data['code'] in ['OR', 'ARG'] and pay_method['code'] == 'DZD':
            rate = self.spin_rate.value()
            if rate > 0:
                grams_equiv = amt_given / rate
                total_effect = grams_equiv + remise_given
                self.lbl_summary.setText(f"Équiv. Payé : {grams_equiv:.3f} {debt_data['symbol']} | Remise : {remise_given:.3f} {debt_data['symbol']}")
            else:
                self.lbl_summary.setText("Veuillez saisir un taux valide.")
        else:
            self.lbl_summary.setText("Conversion non configurée pour ce type.")

    def process_payment(self):
        debt_data = self.combo_debt.currentData()
        pay_method = self.combo_payment_method.currentData()
        amt_given = self.spin_amount.value()
        remise_given = self.spin_remise.value()
        
        if amt_given <= 0 and remise_given <= 0: return
        
        if amt_given > 0:
            deposit_currency_id = debt_data['currency_id']
            deposit_amount = amt_given
            rate_note = ""
            
            if debt_data['currency_id'] != pay_method['id'] and pay_method['code'] == 'DZD':
                rate = self.spin_rate.value()
                if rate <= 0:
                    QMessageBox.warning(self, "Erreur", "Taux de conversion invalide.")
                    return
                deposit_amount = amt_given / rate
                rate_note = f" (Taux: {rate} DA/g)"
                
                # 🟢 حفظ سعر صرف الذهب الجديد في قاعدة البيانات
                self.manager.currencies.update_exchange_rate(debt_data['currency_id'], rate)
                
            self.manager.customers.add_transaction(
                client_id=self.client['id'], trans_type='DEPOSIT', amount=deposit_amount,
                currency_id=deposit_currency_id, description=f"Règlement de dette au comptoir{rate_note}", user_id=self.session_info['user_id']
            )
            self.manager.cash_box.add_transaction(
                location_id=self.session_info['location_id'], currency_id=pay_method['id'], amount=amt_given,
                transaction_type='INCOME', description=f"Paiement Dette - Client: {self.client['name']}", session_id=self.session_info['id']
            )
            
        if remise_given > 0:
            self.manager.customers.add_transaction(
                client_id=self.client['id'], trans_type='DEPOSIT', amount=remise_given,
                currency_id=debt_data['currency_id'], description="Remise / Réduction sur dette", user_id=self.session_info['user_id']
            )
            
        QMessageBox.information(self, "Succès", "Opération enregistrée avec succès.")
        self.accept()
    
class PaymentDistributionDialog(QDialog):
    def __init__(self, cart_items, total_paid, parent=None):
        super().__init__(parent)
        self.cart_items = cart_items
        self.total_paid = total_paid
        self.vkb = None

        # حساب الإجماليات
        self.total_cart_price = sum(float(item.get('cart_line_total', 0)) for item in self.cart_items)
        self.total_weight = sum(float(item.get('cart_sold_weight', 0)) for item in self.cart_items)
        self.global_rate = (self.total_cart_price / self.total_weight) if self.total_weight > 0 else 1.0
        
        self.unpaid_amount = self.total_cart_price - self.total_paid
        self.unpaid_weight = (self.unpaid_amount / self.global_rate) if self.global_rate > 0 else 0.0

        self.setWindowTitle("Distribution du Paiement (Acompte)")
        self.resize(850, 500) # زيادة العرض قليلاً لاستيعاب العمود الجديد
        
        # 🟢 إجبار النافذة على الظهور بدون حواف نظام التشغيل العلوية لتلتصق تماماً (اختياري لكنه يضمن الصعود)
        self.setWindowFlags(Qt.Dialog | Qt.WindowTitleHint | Qt.CustomizeWindowHint)
        
        self.setStyleSheet("""
            QDialog { background-color: white; border: 2px solid #2c3e50; }
            QTableWidget { font-size: 16px; border: 1px solid #dcdde1; }
            QHeaderView::section { background-color: #f8f9fa; font-size: 14px; font-weight: bold; padding: 10px; color: #2c3e50; }
            QDoubleSpinBox { font-size: 18px; font-weight: bold; color: #2c3e50; border: 2px solid #bdc3c7; border-radius: 6px; padding: 5px; }
            QDoubleSpinBox:focus { border: 2px solid #3498db; background-color: #f1f8ff; }
        """)
        self.init_ui()
        self.auto_distribute()

    def showEvent(self, event):
        super().showEvent(event)
        # 🟢 استخدام QTimer لضمان انتقال النافذة للأعلى بعد اكتمال رسمها
        QTimer.singleShot(10, self.move_to_top)

    def move_to_top(self):
        # 🟢 نقل النافذة إلى أعلى منتصف الشاشة
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        self.move(x, 10) # 10 بيكسل من الحافة العلوية

    def show_virtual_keyboard(self):
        from ui.tools.virtual_keyboard import VirtualKeyboardDialog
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
        layout.setSpacing(15)
        layout.setContentsMargins(15, 15, 15, 15)
        
        # Header Info
        info_layout = QHBoxLayout()
        self.lbl_info = QLabel(f"Montant Payé: {self.total_paid:,.2f} DA")
        self.lbl_info.setStyleSheet("font-size: 18px; font-weight: bold; color: #2980b9; padding: 5px;")
        
        self.lbl_debt = QLabel()
        if self.total_weight > 0:
            self.lbl_debt.setText(f"Reste Facture (Or): {self.unpaid_weight:,.2f} g")
        else:
            self.lbl_debt.setText(f"Reste Facture: {self.unpaid_amount:,.2f} DA")
        self.lbl_debt.setStyleSheet("font-size: 18px; font-weight: bold; color: #8e44ad; background-color: #f4ecf8; border-radius: 6px; padding: 8px;")
        
        self.lbl_remaining = QLabel("Reste à allouer: 0.00 DA")
        self.lbl_remaining.setStyleSheet("font-size: 18px; font-weight: bold; color: #c0392b; padding: 5px;")
        
        info_layout.addWidget(self.lbl_info)
        info_layout.addStretch()
        info_layout.addWidget(self.lbl_debt)
        info_layout.addStretch()
        info_layout.addWidget(self.lbl_remaining)
        layout.addLayout(info_layout)
        
        # 🟢 Table (أصبح 5 أعمدة لإضافة عمود الوزن المتبقي)
        self.table = QTableWidget(len(self.cart_items), 5)
        self.table.setHorizontalHeaderLabels(["Article (Poids)", "Prix Total", "Montant Alloué", "Reste (Poids)", "Statut"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        
        self.table.verticalHeader().setDefaultSectionSize(65)
        self.table.verticalHeader().setVisible(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(self.table)
        
        self.spinboxes = []
        for i, item in enumerate(self.cart_items):
            name = item.get('name', 'Article')
            price = float(item.get('cart_line_total', 0))
            is_weight = (item.get('item_type', 'WEIGHT') == 'WEIGHT')
            weight = float(item.get('cart_sold_weight', 0)) if is_weight else 0
            
            # عرض اسم المنتج مع وزنه الأصلي
            name_display = f"{name} ({weight:.2f}g)" if is_weight else f"{name}"
            it_name = QTableWidgetItem(name_display)
            it_name.setFont(QFont("", 12, QFont.Bold))
            self.table.setItem(i, 0, it_name)
            
            it_price = QTableWidgetItem(f"{price:,.2f}")
            it_price.setTextAlignment(Qt.AlignCenter)
            it_price.setFont(QFont("", 12, QFont.Bold))
            self.table.setItem(i, 1, it_price)
            
            spin = QDoubleSpinBox()
            spin.setRange(0, price)
            spin.setDecimals(2)
            spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
            spin.setAlignment(Qt.AlignCenter)
            spin.setFixedHeight(45) 
            spin.valueChanged.connect(self.calculate_remaining)
            
            spin_cont = QWidget()
            spin_lay = QHBoxLayout(spin_cont)
            spin_lay.setContentsMargins(5, 5, 5, 5)
            spin_lay.addWidget(spin)
            self.table.setCellWidget(i, 2, spin_cont)
            self.spinboxes.append(spin)
            
            # 🟢 Label لعرض الوزن المتبقي ديناميكياً
            lbl_reste = QLabel("0.00 g")
            lbl_reste.setAlignment(Qt.AlignCenter)
            lbl_reste.setStyleSheet("font-size: 15px; font-weight: bold; color: #e74c3c;")
            self.table.setCellWidget(i, 3, lbl_reste)
            
            it_status = QTableWidgetItem("RÉSERVÉ")
            it_status.setTextAlignment(Qt.AlignCenter)
            it_status.setFont(QFont("", 11, QFont.Bold))
            self.table.setItem(i, 4, it_status)
            
        # Buttons 
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        btn_kb = QPushButton("⌨️ Clavier")
        btn_kb.setFixedHeight(50)
        btn_kb.setStyleSheet("background-color: #7f8c8d; color: white; font-weight: bold; border-radius: 8px; font-size: 16px; padding: 0 15px;")
        btn_kb.clicked.connect(self.show_virtual_keyboard)
        
        btn_auto = QPushButton("🔄 Auto Distribution")
        btn_auto.setFixedHeight(50)
        btn_auto.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; border-radius: 8px; font-size: 16px; padding: 0 15px;")
        btn_auto.clicked.connect(self.auto_distribute)
        
        btn_cancel = QPushButton("❌ Annuler")
        btn_cancel.setFixedHeight(50)
        btn_cancel.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold; border-radius: 8px; font-size: 16px; padding: 0 20px;")
        btn_cancel.clicked.connect(self.reject)

        btn_ok = QPushButton("✅ Valider")
        btn_ok.setFixedHeight(50)
        btn_ok.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; border-radius: 8px; font-size: 16px; padding: 0 20px;")
        btn_ok.clicked.connect(self.validate)
        
        btn_layout.addWidget(btn_kb)
        btn_layout.addWidget(btn_auto)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        layout.addLayout(btn_layout)
        
    def auto_distribute(self):
        remaining = self.total_paid
        for i, item in enumerate(self.cart_items):
            price = float(item.get('cart_line_total', 0))
            spin = self.spinboxes[i]
            spin.blockSignals(True)
            if remaining >= price:
                spin.setValue(price)
                remaining -= price
            else:
                spin.setValue(remaining)
                remaining = 0
            spin.blockSignals(False)
        self.calculate_remaining()
        
    def calculate_remaining(self):
        allocated = sum(spin.value() for spin in self.spinboxes)
        rem = self.total_paid - allocated
        self.lbl_remaining.setText(f"Reste à allouer: {rem:,.2f} DA")
        
        if abs(rem) > 0.01:
            self.lbl_remaining.setStyleSheet("font-size: 18px; font-weight: bold; color: #c0392b; padding: 5px;")
        else:
            self.lbl_remaining.setStyleSheet("font-size: 18px; font-weight: bold; color: #27ae60; padding: 5px;")
            
        for i, item in enumerate(self.cart_items):
            price = float(item.get('cart_line_total', 0))
            allocated_val = self.spinboxes[i].value()
            
            # 🟢 حساب الوزن المتبقي لهذه القطعة بالذات
            is_weight = (item.get('item_type', 'WEIGHT') == 'WEIGHT')
            unpaid_amt = price - allocated_val
            lbl_reste = self.table.cellWidget(i, 3)
            
            if is_weight:
                weight = float(item.get('cart_sold_weight', 0))
                item_rate = (price / weight) if weight > 0 else 1.0
                rem_weight = (unpaid_amt / item_rate) if item_rate > 0 else 0.0
                lbl_reste.setText(f"{rem_weight:.2f} g")
            else:
                lbl_reste.setText(f"{unpaid_amt:,.0f} DA")

            status_item = self.table.item(i, 4)
            
            if abs(unpaid_amt) < 0.01:
                status_item.setText("LIVRÉ")
                status_item.setForeground(QColor("#27ae60")) # الأخضر
                lbl_reste.setStyleSheet("font-size: 15px; font-weight: bold; color: #bdc3c7;") # رمادي لأنها دُفعت
            else:
                status_item.setText("RÉSERVÉ")
                status_item.setForeground(QColor("#c0392b")) # الأحمر
                lbl_reste.setStyleSheet("font-size: 16px; font-weight: bold; color: #e74c3c;") # أحمر بارز للمتبقي

    def validate(self):
        allocated = sum(spin.value() for spin in self.spinboxes)
        if abs(self.total_paid - allocated) > 0.01:
            QMessageBox.warning(self, "Erreur", "Veuillez allouer la totalité du montant payé avant de valider.")
            return
            
        for i, item in enumerate(self.cart_items):
            item['allocated_payment'] = self.spinboxes[i].value()
            price = float(item.get('cart_line_total', 0))
            item['item_status'] = "LIVRÉ" if abs(price - item['allocated_payment']) < 0.01 else "RÉSERVÉ"
            
        self.accept()

class WeightFilterDialog(QDialog):
    def __init__(self, current_min, current_max, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Filtre de Poids")
        self.setFixedSize(400, 450)
        self.setStyleSheet("QDialog { background-color: #f4f7fa; border: 2px solid #2c3e50; border-radius: 12px; }")
        
        # القيم الحالية
        self.val_min = float(current_min) if current_min is not None else 0.0
        self.val_max = float(current_max) if current_max is not None else 1000.0
        self.cleared = False # لتتبع ما إذا تم الضغط على زر إعادة التعيين

        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(20)
        layout.setContentsMargins(30, 30, 30, 30)

        # العنوان
        header_lbl = QLabel("🎯 Filtrer par Poids (g)")
        header_lbl.setStyleSheet("font-size: 22px; font-weight: bold; color: #2c3e50; margin-bottom: 10px;")
        header_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(header_lbl)

        # قسم الإدخال (الحد الأدنى)
        layout.addWidget(QLabel("Poids Minimum :"))
        self.btn_min = QPushButton(f"{self.val_min:.2f} g")
        self.btn_min.setFixedHeight(70)
        self.btn_min.setCursor(Qt.PointingHandCursor)
        self.btn_min.setStyleSheet(self.input_button_style())
        self.btn_min.clicked.connect(lambda: self.open_numpad("min"))
        layout.addWidget(self.btn_min)

        # قسم الإدخال (الحد الأقصى)
        layout.addWidget(QLabel("Poids Maximum :"))
        self.btn_max = QPushButton(f"{self.val_max:.2f} g")
        self.btn_max.setFixedHeight(70)
        self.btn_max.setCursor(Qt.PointingHandCursor)
        self.btn_max.setStyleSheet(self.input_button_style())
        self.btn_max.clicked.connect(lambda: self.open_numpad("max"))
        layout.addWidget(self.btn_max)

        layout.addStretch()

        # أزرار التحكم السفلية
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(15)

        self.btn_reset = QPushButton(" Réinitialiser")
        self.btn_reset.setIcon(qta.icon("fa5s.undo", color="white"))
        self.btn_reset.setFixedHeight(60)
        self.btn_reset.setStyleSheet("background-color: #7f8c8d; color: white; font-weight: bold; font-size: 16px; border-radius: 10px;")
        self.btn_reset.clicked.connect(self.clear_filter)

        self.btn_apply = QPushButton(" Appliquer")
        self.btn_apply.setIcon(qta.icon("fa5s.check", color="white"))
        self.btn_apply.setFixedHeight(60)
        self.btn_apply.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; font-size: 18px; border-radius: 10px;")
        self.btn_apply.clicked.connect(self.accept)

        btn_layout.addWidget(self.btn_reset, 1)
        btn_layout.addWidget(self.btn_apply, 2)
        layout.addLayout(btn_layout)

    def input_button_style(self):
        # تصميم زر الإدخال ليكون كبيراً ومناسباً للمس
        return """
            QPushButton {
                background-color: white; border: 2px solid #bdc3c7; border-radius: 12px;
                font-size: 24px; font-weight: bold; color: #3498db; text-align: center;
                padding: 5px; /* إضافة مسافة داخلية إذا لزم الأمر */
            }
            QPushButton:pressed { background-color: #ebf5fb; border-color: #3498db; }
        """

    def open_numpad(self, target):
        title = "Poids Minimum" if target == "min" else "Poids Maximum"
        initial = self.val_min if target == "min" else self.val_max
        
        # استخدام VirtualNumpad لدعم الفواصل العشرية
        from ui.tools.virtual_numpad import VirtualNumpad # تأكد من استيرادها
        pad = VirtualNumpad(title, allow_decimal=True, initial_value=initial, parent=self)
        
        if pad.exec() == QDialog.Accepted:
            val_str = pad.get_value()
            try:
                val = float(val_str) if val_str else 0.0
                if target == "min":
                    self.val_min = val
                    self.btn_min.setText(f"{val:.2f} g")
                else:
                    self.val_max = val
                    self.btn_max.setText(f"{val:.2f} g")
            except ValueError:
                # في حالة كان الإدخال غير رقمي، تجاهله
                pass

    def clear_filter(self):
        self.cleared = True
        self.accept()

class POSInterfaceWidget(QWidget):
    def __init__(self, manager, session_info, on_close_session_callback):
        super().__init__()
        self.manager = manager
        self.session_info = session_info
        self.on_close_session = on_close_session_callback
        
        self.cart_items = []
        self.calculated_discount_amount = 0.0 
        self.products_cache = {}
        self.clients_data = [] 
        self.current_client_id = 1 
        
        # 🟢 متغيرات فلتر الوزن
        self.filter_min_weight = None
        self.filter_max_weight = None
        
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(15) 
        
        header = QFrame()
        header.setStyleSheet("background-color: #ecf0f1; border-radius: 8px; padding: 5px;")
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(10, 10, 10, 10)
        
        lbl_caisse = QLabel(f"🖥️ Caisse: {self.session_info['location_name']}")
        lbl_caisse.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c3e50;")
        h_lay.addWidget(lbl_caisse)
        h_lay.addStretch()
        
        btn_audit = QPushButton(" Audit (Caisse)")
        btn_audit.setIcon(qta.icon("fa5s.clipboard-check", color="white"))
        btn_audit.setFixedHeight(45)
        btn_audit.setStyleSheet("background-color: #e67e22; color: white; font-weight: bold; border-radius: 6px; padding: 0 20px; font-size: 15px;")
        btn_audit.clicked.connect(self.perform_audit)
        h_lay.addWidget(btn_audit)
        h_lay.addSpacing(15)
        
        # 🟢 إضافة زر مبيعات اليوم هنا (في الواجهة الصحيحة)
        btn_daily_sales = QPushButton(" Ventes du Jour")
        btn_daily_sales.setIcon(qta.icon("fa5s.list-alt", color="white"))
        btn_daily_sales.setFixedHeight(45)
        btn_daily_sales.setStyleSheet("background-color: #8e44ad; color: white; font-weight: bold; border-radius: 6px; padding: 0 20px; font-size: 15px;")
        btn_daily_sales.clicked.connect(self.open_daily_sales)
        h_lay.addWidget(btn_daily_sales)
        h_lay.addSpacing(15)
        
        btn_close = QPushButton(" Fermer Session")
        btn_close.setIcon(qta.icon("fa5s.lock", color="white"))
        btn_close.setFixedHeight(45)
        btn_close.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold; border-radius: 6px; padding: 0 20px; font-size: 15px;")
        btn_close.clicked.connect(self.request_close)
        h_lay.addWidget(btn_close)
        main_layout.addWidget(header)

        input_row = QHBoxLayout()
        
        # --- Client Selection ---
        client_container = QWidget()
        client_vbox = QVBoxLayout(client_container)
        client_vbox.setContentsMargins(0,0,0,0)
        client_vbox.setSpacing(5)
        
        lbl_client = QLabel("Client actuel:")
        lbl_client.setStyleSheet("font-size: 16px; font-weight: bold; color: #7f8c8d;")
        
        self.btn_select_client = QPushButton("Client Passager")
        self.btn_select_client.setIcon(qta.icon("fa5s.user", color="#3498db"))
        self.btn_select_client.setIconSize(QSize(20, 20))
        self.btn_select_client.setFixedWidth(300)
        self.btn_select_client.setFixedHeight(50)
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
        
        debt_hbox = QHBoxLayout()
        self.lbl_client_debt = QLabel("")
        self.lbl_client_debt.setStyleSheet("color: #e74c3c; font-weight: bold; font-size: 13px;")
        
        self.btn_pay_debt = QPushButton("💸 Régler Dette")
        self.btn_pay_debt.setStyleSheet("background-color: #f39c12; color: white; font-weight: bold; border-radius: 4px; padding: 5px 10px;")
        self.btn_pay_debt.setCursor(Qt.PointingHandCursor)
        self.btn_pay_debt.setVisible(False)
        self.btn_pay_debt.clicked.connect(self.open_debt_payment_dialog)
        
        debt_hbox.addWidget(self.lbl_client_debt)
        debt_hbox.addWidget(self.btn_pay_debt)
        debt_hbox.addStretch()
        
        client_vbox.addWidget(lbl_client)
        client_vbox.addWidget(self.btn_select_client)
        client_vbox.addLayout(debt_hbox)
        
        input_row.addWidget(client_container, alignment=Qt.AlignTop)
        input_row.addSpacing(20)

        # --- Barcode and Search ---
        barcode_container = QWidget()
        barcode_vbox = QVBoxLayout(barcode_container)
        barcode_vbox.setContentsMargins(0,0,0,0)
        barcode_vbox.setSpacing(5)
        
        lbl_barcode = QLabel("Recherche Article / Code-barres:")
        lbl_barcode.setStyleSheet("font-size: 16px; font-weight: bold; color: #7f8c8d;")
        barcode_vbox.addWidget(lbl_barcode)
        
        bar_row = QHBoxLayout()
        self.inp_barcode = QLineEdit()

        self.inp_barcode.installEventFilter(self)
        self.inp_barcode.setPlaceholderText("Scanner ou taper le nom...")
        
        # 🟢 إضافة هذا السطر الجديد لاعتراض أزرار الكيبورد قبل كتابتها
        self.inp_barcode.installEventFilter(self)
        self.inp_barcode.setPlaceholderText("Scanner ou taper le nom...")
        self.inp_barcode.setFixedHeight(50)
        self.inp_barcode.setStyleSheet("""
            QLineEdit { font-size: 18px; font-weight: bold; border: 2px solid #3498db; border-radius: 6px; padding: 0 15px; }
            QLineEdit:focus { background-color: #ebf5fb; border: 2px solid #2980b9; }
        """)
        
        self.product_completer = QCompleter([])
        self.product_completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.product_completer.setFilterMode(Qt.MatchContains)
        self.product_completer.setCompletionMode(QCompleter.PopupCompletion)
        
        popup = self.product_completer.popup()
        popup.setMinimumWidth(500) 
        popup.setStyleSheet("""
            QListView { font-size: 18px; font-weight: bold; background-color: white; border: 2px solid #3498db; border-radius: 6px; }
            QListView::item { padding: 12px; border-bottom: 1px solid #ecf0f1; }
            QListView::item:selected { background-color: #3498db; color: white; }
        """)
        self.inp_barcode.setCompleter(self.product_completer)
        self.inp_barcode.returnPressed.connect(self.on_barcode_entered)
        self.inp_barcode.textChanged.connect(self.on_text_changed_auto_add) 
        self.product_completer.activated.connect(self.on_completer_activated)
        
        bar_row.addWidget(self.inp_barcode)
        
        # Numpad Button
        btn_manual_code = QPushButton()
        btn_manual_code.setIcon(qta.icon("fa5s.keyboard", color="white"))
        btn_manual_code.setFixedSize(60, 50)
        btn_manual_code.setStyleSheet("background-color: #34495e; border-radius: 6px;")
        btn_manual_code.clicked.connect(self.open_numpad_for_barcode)
        bar_row.addWidget(btn_manual_code)
        
        # 🟢 Filter Button
        self.btn_weight_filter = QPushButton()
        self.btn_weight_filter.setIcon(qta.icon("fa5s.filter", color="white"))
        self.btn_weight_filter.setFixedSize(60, 50)
        self.btn_weight_filter.setStyleSheet("background-color: #7f8c8d; border-radius: 6px;")
        self.btn_weight_filter.clicked.connect(self.open_weight_filter)
        bar_row.addWidget(self.btn_weight_filter)
        
        barcode_vbox.addLayout(bar_row)
        input_row.addWidget(barcode_container, alignment=Qt.AlignTop)
        
        main_layout.addLayout(input_row)

        # --- Cart Table ---
        self.cart_table = QTableWidget(0, 6) 
        self.cart_table.setHorizontalHeaderLabels(["Code", "Article", "Dispo.", "À Vendre", "Total", "Act."])
        
        header = self.cart_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.Fixed)
        self.cart_table.setColumnWidth(5, 70) 
        self.cart_table.verticalHeader().setDefaultSectionSize(65)
        self.cart_table.setStyleSheet("""
            QTableWidget { font-size: 16px; background-color: white; }
            QHeaderView::section { font-size: 15px; font-weight: bold; background-color: #f8f9fa; padding: 10px; }
            QTableWidget::item { padding: 10px; }
        """)
        self.cart_table.setFocusPolicy(Qt.NoFocus)
        self.cart_table.setSelectionMode(QTableWidget.NoSelection) 
        self.cart_table.setEditTriggers(QTableWidget.NoEditTriggers)
        
        # Touch Scrolling
        QScroller.grabGesture(self.cart_table.viewport(), QScroller.TouchGesture)
        self.cart_table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        
        main_layout.addWidget(self.cart_table)

        # --- Bottom Section (Checkout & Totals) ---
        bottom_layout = QHBoxLayout()
        
        btns_frame = QFrame()
        btns_layout = QVBoxLayout(btns_frame)
        btns_layout.setContentsMargins(0,0,0,0)
        btns_layout.setSpacing(15)
        
        btn_direct = QPushButton(" PAIEMENT RAPIDE (DZD)")
        btn_direct.setIcon(qta.icon("fa5s.money-bill-wave", color="white"))
        btn_direct.setFixedHeight(80) 
        btn_direct.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold; border-radius: 8px; font-size: 18px;")
        btn_direct.clicked.connect(self.quick_checkout_dzd)
        
        btn_multi = QPushButton(" PAIEMENT MULTI-DEVISES")
        btn_multi.setIcon(qta.icon("fa5s.coins", color="white"))
        btn_multi.setFixedHeight(80)
        btn_multi.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; border-radius: 8px; font-size: 18px;")
        btn_multi.clicked.connect(self.checkout)
        
        btns_layout.addWidget(btn_direct)
        btns_layout.addWidget(btn_multi)
        
        bottom_layout.addWidget(btns_frame, stretch=1)
        
        totals_box = QGroupBox("Facturation")
        totals_box.setStyleSheet("QGroupBox { font-weight: bold; font-size: 16px; border: 2px solid #dcdde1; border-radius: 8px; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }")
        t_lay = QFormLayout(totals_box)
        t_lay.setContentsMargins(20, 20, 20, 20)
        t_lay.setVerticalSpacing(15)
        
        self.lbl_total_raw = QLabel("0.00 DA")
        self.lbl_total_raw.setStyleSheet("font-size: 20px; font-weight: bold; color: #34495e;")
        
        discount_layout = QHBoxLayout()
        self.combo_disc_type = QComboBox()
        self.combo_disc_type.addItems(["Montant (DA)", "Pourcentage (%)"])
        
        combo_touch_style = """
            QComboBox { font-size: 16px; font-weight: bold; height: 45px; }
            QComboBox QAbstractItemView {
                border: 2px solid #3498db;
                selection-background-color: #3498db;
            }
            QComboBox QAbstractItemView::item {
                min-height: 50px;
                padding: 10px;
            }
        """
        self.combo_disc_type.setStyleSheet(combo_touch_style)
        self.combo_disc_type.currentIndexChanged.connect(self.on_discount_type_changed)
        
        self.btn_discount_value = QPushButton("0.00")
        self.btn_discount_value.setFixedHeight(45)
        self.btn_discount_value.setStyleSheet("background-color: white; border: 2px solid #bdc3c7; border-radius: 6px; font-size: 16px; font-weight: bold; text-align: right; padding-right: 10px;")
        self.btn_discount_value.clicked.connect(self.open_numpad_for_discount)
        self.raw_discount_val = 0.0
        
        discount_layout.addWidget(self.combo_disc_type)
        discount_layout.addWidget(self.btn_discount_value)
        
        self.lbl_net_to_pay = QLabel("0.00 DA") 
        self.lbl_net_to_pay.setStyleSheet("font-size: 36px; font-weight: 900; color: #c0392b;")
        self.lbl_net_to_pay.setAlignment(Qt.AlignRight)
        
        t_lay.addRow("Total Brut:", self.lbl_total_raw)
        t_lay.addRow("Remise:", discount_layout)
        t_lay.addRow(QFrame(frameShape=QFrame.HLine))
        t_lay.addRow("NET À PAYER:", self.lbl_net_to_pay)
        
        bottom_layout.addWidget(totals_box, stretch=1)
        main_layout.addLayout(bottom_layout)
        
        self.inp_barcode.setFocus()
        QTimer.singleShot(100, self.load_data)

    def open_daily_sales(self):
        # 🟢 فتح نافذة مبيعات اليوم
        dlg = DailySalesDialog(self.manager, self)
        dlg.exec()
        # تحديث قائمة المنتجات بعد إغلاق النافذة
        self.load_inventory_cache()


    def eventFilter(self, obj, event):
        # هذه الدالة تلتقط الحرف من القارئ قبل أن يظهر في الحقل
        if obj == self.inp_barcode and event.type() == QEvent.Type.KeyPress:
            text = event.text()
            if text:
                # خريطة تحويل الكيبورد الفرنسي (بدون Shift) إلى أرقام
                azerty_map = str.maketrans("&é\"'(-è_çà", "1234567890")
                corrected_text = text.translate(azerty_map).upper()
                
                # إذا تم الضغط على رمز فرنسي أو حرف صغير، نستبدله فوراً
                if text != corrected_text:
                    self.inp_barcode.insert(corrected_text)
                    return True # نمنع الحرف الأصلي الخاطئ من الدخول لتجنب التكرار
        
        return super().eventFilter(obj, event)

    def force_french_keyboard(self):
        """إجبار النظام على استخدام اللغة الفرنسية بشكل صحيح وتطبيقه على النافذة الحالية"""
        import platform
        if platform.system() == "Windows":
            try:
                import ctypes
                user32 = ctypes.WinDLL('user32', use_last_error=True)
                
                # 1. تحميل تخطيط لوحة المفاتيح الفرنسية
                # KLF_ACTIVATE = 1
                # KLF_SETFORPROCESS = 0x00000100 (لتطبيقه على كامل العملية)
                hkl = user32.LoadKeyboardLayoutW("0000040C", 1 | 0x00000100)
                
                # 2. الحصول على Handle (معرف) النافذة الحالية من PySide6
                hwnd = int(self.window().winId())
                
                # 3. إرسال أمر إجباري للنافذة لتغيير لغة الإدخال فوراً
                # WM_INPUTLANGCHANGEREQUEST = 0x0050
                if hwnd:
                    user32.PostMessageW(hwnd, 0x0050, 0, hkl)
                    
            except Exception as e:
                print(f"Erreur changement clavier: {e}")

    def open_weight_filter(self):
        dlg = WeightFilterDialog(self.filter_min_weight, self.filter_max_weight, self)
        
        if dlg.exec() == QDialog.Accepted:
            if dlg.cleared:
                self.filter_min_weight = None
                self.filter_max_weight = None
                self.btn_weight_filter.setStyleSheet("background-color: #7f8c8d; border-radius: 6px;")
            else:
                self.filter_min_weight = dlg.val_min # استخدام القيمة المخزنة في الكلاس
                self.filter_max_weight = dlg.val_max # استخدام القيمة المخزنة في الكلاس
                self.btn_weight_filter.setStyleSheet("background-color: #e67e22; border-radius: 6px;")
            
            self.load_inventory_cache()
            self.inp_barcode.setFocus()
        else:
            pass

    def open_client_selection_dialog(self):
        dlg = ClientSelectionDialog(self.manager, self)
        if dlg.exec():
            self.load_clients(keep_client_id=dlg.selected_client_id)

    def set_current_client(self, client_id, is_reserved_auto=False):
        self.current_client_id = client_id
        client = next((c for c in self.clients_data if c['id'] == client_id), None)
        
        if client:
            if is_reserved_auto:
                self.btn_select_client.setText(f" {client['name']} (Réservé)")
                self.btn_select_client.setStyleSheet("""
                    QPushButton {
                        font-size: 18px; font-weight: bold; color: white;
                        background-color: #8e44ad; border: 2px solid #9b59b6; border-radius: 8px;
                        text-align: left; padding-left: 15px;
                    }
                """)
            else:
                self.btn_select_client.setText(f" {client['name']}")
                self.btn_select_client.setStyleSheet("""
                    QPushButton {
                        font-size: 18px; font-weight: bold; color: #2c3e50;
                        background-color: white; border: 2px solid #bdc3c7; border-radius: 8px;
                        text-align: left; padding-left: 15px;
                    }
                    QPushButton:hover { border: 2px solid #3498db; background-color: #f1f8ff; }
                """)
                
            if client_id != 1: 
                debts = [b for b in client.get('balances', []) if float(b.get('balance') or 0) < -0.001]
                if debts:
                    debt_texts = [f"{abs(float(d['balance'])):,.2f} {d['symbol']}" for d in debts]
                    self.lbl_client_debt.setText("Dettes: " + " | ".join(debt_texts))
                    self.btn_pay_debt.setVisible(True)
                else:
                    self.lbl_client_debt.setText("Aucune dette.")
                    self.lbl_client_debt.setStyleSheet("color: #27ae60; font-size: 13px;")
                    self.btn_pay_debt.setVisible(False)
            else:
                self.lbl_client_debt.setText("")
                self.btn_pay_debt.setVisible(False)

    def open_debt_payment_dialog(self):
        client = next((c for c in self.clients_data if c['id'] == self.current_client_id), None)
        if client:
            # Note: Ensure QuickDebtPaymentDialog is defined in your imports or same file
            dlg = QuickDebtPaymentDialog(client, self.manager, self.session_info, self)
            if dlg.exec():
                self.load_clients(keep_client_id=self.current_client_id) 

    def open_numpad_for_barcode(self):
        pad = VirtualNumpad("Saisir Code", allow_decimal=False, parent=self)
        if pad.exec() == QDialog.Accepted:
            val = pad.get_value()
            if val:
                self.inp_barcode.setText(val)
                self.on_barcode_entered()

    def open_numpad_for_discount(self):
        pad = VirtualNumpad("Saisir Remise", allow_decimal=True, parent=self)
        if pad.exec() == QDialog.Accepted:
            val = pad.get_value()
            if val:
                self.raw_discount_val = float(val)
                self.update_discount_btn_text()
                self.update_totals()

    def update_discount_btn_text(self):
        suffix = " DA" if self.combo_disc_type.currentIndex() == 0 else " %"
        self.btn_discount_value.setText(f"{self.raw_discount_val:.2f}{suffix}")

    def on_discount_type_changed(self, index):
        if index == 1 and self.raw_discount_val > 100: self.raw_discount_val = 0.0 
        self.update_discount_btn_text()
        self.update_totals()

    def get_valid_client_id(self):
        return self.current_client_id 

    def load_data(self):
        self.load_clients()
        self.load_inventory_cache()
        self.inp_barcode.setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_data()
        self.inp_barcode.setFocus()
        # تطبيق تغيير اللغة بعد 100 جزء من الثانية لضمان جاهزية النافذة
        QTimer.singleShot(100, self.force_french_keyboard)

    def refresh_data(self):
        self.load_data()

    def load_clients(self, keep_client_id=None, is_reserved_auto=False):
        try:
            self.clients_data = self.manager.customers.get_all_customers_with_balances()
            target_id = keep_client_id
            if not target_id:
                default_client = next((c for c in self.clients_data if "passager" in c['name'].lower() or "comptoir" in c['name'].lower()), None)
                target_id = default_client['id'] if default_client else 1
            self.set_current_client(target_id, is_reserved_auto)
        except Exception as e:
            print(f"Error loading clients: {e}")

    def load_inventory_cache(self):
        """تحديث الذاكرة وقائمة البحث بناءً على الفلاتر النشطة"""
        self.products_cache = {}
        completer_list = []
        
        # التحقق إذا كان الفلتر مفعلاً
        is_filter_active = (self.filter_min_weight is not None and self.filter_max_weight is not None)

        try:
            # جلب المنتجات المتوفرة فقط (كمية > 0)
            items = self.manager.inventory.get_inventory_paginated(limit=10000, offset=0, show_zero_stock=False)[0]
            
            for item in items:
                code = str(item.get('barcode') or '').strip()
                name = str(item.get('name') or '').strip()
                item_type = item.get('item_type', 'WEIGHT')
                is_weight_item = (item_type == 'WEIGHT')
                
                # جلب الوزن الفعلي المتبقي
                current_weight = float(item.get('remaining_weight') or item.get('weight') or 0.0)

                # --- منطق الفلترة الصارم ---
                if is_filter_active:
                    # إذا كان الفلتر مفعلاً، نتجاهل أي شيء ليس ذهب/فضة (بما أنها لا تملك وزناً للفلترة)
                    if not is_weight_item:
                        continue
                    
                    # التحقق من نطاق الوزن (دعم الفواصل بدقة)
                    if not (self.filter_min_weight <= current_weight <= self.filter_max_weight):
                        continue

                # إذا وصلنا هنا، يعني المنتج مر من الفلتر أو لا يوجد فلتر
                if code:
                    # إضافة للمخزن المؤقت (لكي يعمل الإدخال المباشر للباركود أيضاً وفق الفلتر)
                    self.products_cache[code] = item
                    
                    # تجهيز النص المعروض في قائمة الاقتراحات
                    if is_weight_item:
                        display_str = f"{code} | {name} | {current_weight:.2f}g"
                    else:
                        display_str = f"{code} | {name}"
                        
                    completer_list.append(display_str)

        except Exception as e:
            print(f"Erreur Cache: {e}")

        # تحديث الموديل الخاص بالبحث
        model = QStringListModel(completer_list)
        self.product_completer.setModel(model)

    def on_text_changed_auto_add(self, text):
        text = text.strip()
        if not text: return
        
        if text in self.products_cache:
            item = self.products_cache[text]
            self.add_item_to_cart_logic(item)
            if self.product_completer.popup().isVisible():
                self.product_completer.popup().hide()
            self.force_clear_barcode()
            QTimer.singleShot(0, self.force_clear_barcode)

    def showEvent(self, event):
        super().showEvent(event)
        self.load_data()
        self.inp_barcode.setFocus()

    def on_completer_activated(self, text):
        if " | " in text:
            # 🟢 سيعمل بشكل سليم حتى لو أضفنا الوزن لأن الباركود هو أول جزء
            barcode = text.split(" | ")[0].strip()
            self.inp_barcode.blockSignals(True)
            self.inp_barcode.setText(barcode)
            self.inp_barcode.blockSignals(False)
            self.on_barcode_entered()

    def on_barcode_entered(self):
        text = self.inp_barcode.text().strip()
        if not text: return
        barcode = text
        if " | " in text: barcode = text.split(" | ")[0].strip()

        if barcode in self.products_cache:
            item = self.products_cache[barcode]
            self.add_item_to_cart_logic(item)
            
            self.force_clear_barcode()
            QTimer.singleShot(0, self.force_clear_barcode)
        else:
            QMessageBox.warning(self, "Article Introuvable", f"Le code '{barcode}' n'existe pas dans le stock.")
            
            self.inp_barcode.setFocus()
            self.inp_barcode.selectAll()

    def force_clear_barcode(self):
        self.inp_barcode.blockSignals(True)  
        self.inp_barcode.clear()             
        self.inp_barcode.blockSignals(False) 
        self.inp_barcode.setFocus()          

    def add_item_to_cart_logic(self, item):
        cart_item = dict(item)
        item_type = cart_item.get('item_type', 'WEIGHT')
        
        reserved_client_id = cart_item.get('reserved_for_client_id')
        if reserved_client_id and str(reserved_client_id) != '1':
            self.load_clients(keep_client_id=int(reserved_client_id), is_reserved_auto=True)
            client_name = next((c['name'] for c in self.clients_data if c['id'] == int(reserved_client_id)), "Inconnu")
            QMessageBox.information(self, "Produit Réservé", f"Ce produit est réservé pour le client : {client_name}.")
        
        # 🟢 إذا كان المنتج ذهب (WEIGHT)
        if item_type == 'WEIGHT':
            rem_qty = int(cart_item.get('remaining_quantity') or cart_item.get('quantity') or 1)
            unit_weight = float(cart_item.get('weight') or 0.0) # وزن القطعة الواحدة
            
            metal_cost = float(cart_item.get('metal_cost_per_gram') or 0)
            labor = float(cart_item.get('labor_cost_per_gram') or 0)
            margin = float(cart_item.get('profit_margin') or 0)
            margin_type = cart_item.get('margin_type', 'FIXED')
            
            if margin_type == 'PERCENTAGE':
                profit_per_gram = (metal_cost + labor) * (margin / 100.0)
            else:
                profit_per_gram = margin
                
            unit_price_per_gram = metal_cost + labor + profit_per_gram
            
            # سعر القطعة الواحدة
            price_per_piece = unit_price_per_gram * unit_weight
            
            cart_item['cart_max_qty'] = rem_qty # الحد الأقصى للقطع المتاحة
            
            # 🟢 السطر الذي كان مفقوداً: جلب الوزن الإجمالي المتبقي للمنتج
            cart_item['cart_max_weight'] = float(cart_item.get('remaining_weight') or cart_item.get('weight') or 0.0) 
            
            cart_item['cart_sold_qty'] = 1      # عند عمل سكان، نبيع قطعة واحدة فقط كافتراضي
            cart_item['cart_unit_weight'] = unit_weight
            cart_item['cart_sold_weight'] = unit_weight * 1 # الوزن المباع حالياً
            
            cart_item['cart_unit_price'] = price_per_piece
            cart_item['cart_line_total'] = price_per_piece * 1
            
        else: # للإكسسوارات والساعات
            rem_q = int(cart_item.get('remaining_quantity') or cart_item.get('quantity') or 1)
            cart_item['cart_max_qty'] = rem_q
            cart_item['cart_sold_qty'] = 1 
            cart_item['cart_sold_weight'] = 0.0
            unit_price = float(cart_item.get('selling_price') or 0.0)
            cart_item['cart_unit_price'] = unit_price
            cart_item['cart_line_total'] = unit_price * 1

        self.cart_items.append(cart_item)
        self.refresh_cart()

    def edit_cart_amount(self, idx):
        if idx < 0 or idx >= len(self.cart_items): 
            return
            
        cart_item = self.cart_items[idx]
        is_weight = (cart_item.get('item_type', 'WEIGHT') == 'WEIGHT')
        
        # Always prompt for quantity (pieces) since the system calculates based on unit price and unit weight
        initial_val = cart_item.get('cart_sold_qty', 1)
        
        pad = VirtualNumpad("Quantity to sell (pcs)", allow_decimal=False, initial_value=initial_val, parent=self)
        if pad.exec() == QDialog.Accepted:
            val_str = pad.get_value()
            if not val_str: 
                return
                
            try: 
                qty = int(val_str)
            except ValueError: 
                return
                
            max_qty = cart_item.get('cart_max_qty', 1)
            
            if qty > max_qty:
                QMessageBox.warning(self, "Insufficient Stock", f"The maximum available quantity is {max_qty} pcs.")
                qty = max_qty
                
            if qty <= 0: 
                return 
            
            # Update sold quantity
            cart_item['cart_sold_qty'] = qty
            
            if is_weight:
                # Update total sold weight (quantity * unit weight)
                unit_weight = cart_item.get('cart_unit_weight', 0.0)
                cart_item['cart_sold_weight'] = qty * unit_weight
                
            # Update total line price (quantity * unit price)
            # Note: cart_unit_price already holds the price for a single piece
            cart_item['cart_line_total'] = cart_item.get('cart_unit_price', 0.0) * qty
                
            self.refresh_cart()

    

    def refresh_cart(self):
        self.cart_table.setRowCount(0)
        for i, item in enumerate(reversed(self.cart_items)):
            self.cart_table.insertRow(i)
            
            barcode_str = str(item.get('barcode') or '')
            name_str = str(item.get('name') or '')
            is_weight = (item.get('item_type', 'WEIGHT') == 'WEIGHT')
            
            is_reserved = bool(item.get('reserved_for_client_id') and str(item.get('reserved_for_client_id')) != '1')
            name_display = name_str + ("  🔒 (Acompte)" if is_reserved else "")
            
            if is_weight:
                dispo_str = f"{item.get('cart_max_weight', 0):.2f} g"
                vendu_str = f"{item.get('cart_sold_weight', 0):.2f} g"
            else:
                dispo_str = f"{item.get('cart_max_qty', 0)} pcs"
                vendu_str = f"{item.get('cart_sold_qty', 0)} pcs"
            
            total_price = float(item.get('cart_line_total', 0.0))
            
            it_code = QTableWidgetItem(barcode_str); it_code.setFont(QFont("", 11, QFont.Bold))
            
            it_name = QTableWidgetItem(name_display)
            it_name.setFont(QFont("", 11))
            if is_reserved: 
                it_name.setForeground(QColor("#8e44ad")) 
                
            self.cart_table.setItem(i, 0, it_code)
            self.cart_table.setItem(i, 1, it_name)
            
            dispo_item = QTableWidgetItem(dispo_str)
            dispo_item.setTextAlignment(Qt.AlignCenter); dispo_item.setFont(QFont("", 11))
            self.cart_table.setItem(i, 2, dispo_item)
            
            real_index = len(self.cart_items) - 1 - i
            
            btn_edit_qty = QPushButton(vendu_str)
            btn_edit_qty.setStyleSheet("background-color: #3498db; color: white; font-weight: bold; font-size: 14px; border-radius: 6px; padding: 5px;")
            btn_edit_qty.setCursor(Qt.PointingHandCursor)
            btn_edit_qty.clicked.connect(lambda checked=False, idx=real_index: self.edit_cart_amount(idx))
            
            qty_container = QWidget(); qty_lay = QHBoxLayout(qty_container); qty_lay.setContentsMargins(5, 5, 5, 5); qty_lay.addWidget(btn_edit_qty)
            self.cart_table.setCellWidget(i, 3, qty_container)
            
            p_item = QTableWidgetItem(f"{total_price:,.2f}")
            p_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter); p_item.setFont(QFont("", 11, QFont.Bold)); p_item.setForeground(Qt.darkGreen)
            self.cart_table.setItem(i, 4, p_item)
            
            btn_delete = QPushButton()
            btn_delete.setIcon(qta.icon("fa5s.trash", color="white")); btn_delete.setIconSize(QSize(20, 20)) 
            btn_delete.setCursor(Qt.PointingHandCursor); btn_delete.setFixedSize(50, 45) 
            btn_delete.setStyleSheet("background-color: #e74c3c; border-radius: 6px;")
            btn_delete.clicked.connect(lambda checked=False, idx=real_index: self.on_delete_clicked(idx))
            
            del_container = QWidget(); del_layout = QHBoxLayout(del_container); del_layout.setContentsMargins(0, 0, 0, 0); del_layout.setAlignment(Qt.AlignCenter); del_layout.addWidget(btn_delete)
            self.cart_table.setCellWidget(i, 5, del_container)
            
        self.update_totals()
        self.inp_barcode.setFocus()

    def on_delete_clicked(self, idx):
        if idx is not None and 0 <= idx < len(self.cart_items):
            del self.cart_items[idx]
            self.refresh_cart()
        self.inp_barcode.setFocus()

    def update_totals(self):
        total_brut = sum(float(item.get('cart_line_total') or 0) for item in self.cart_items)
        self.lbl_total_raw.setText(f"{total_brut:,.2f} DA")
        user_val = self.raw_discount_val
        if self.combo_disc_type.currentIndex() == 1: self.calculated_discount_amount = total_brut * (user_val / 100.0)
        else: self.calculated_discount_amount = user_val
        net = max(0, total_brut - self.calculated_discount_amount)
        self.lbl_net_to_pay.setText(f"{net:,.2f} DA")

    def perform_audit(self):
        try:
            dlg = AuditDialog(self.manager, self.session_info['id'], self)
            dlg.exec()
        except Exception as e: QMessageBox.warning(self, "Erreur", str(e))

    def verify_session_active(self):
        if not self.manager.sessions.is_register_open(self.session_info['location_id']):
            QMessageBox.critical(self, "Erreur Session", "Cette session est fermée ! Impossible de vendre.")
            self.request_close()
            return False
        return True
        
    def _prepare_sale_items(self):
        sale_items_data = []
        for item in self.cart_items:
            sale_item = dict(item)
            sale_item['selling_price'] = item['cart_line_total'] 
            sale_item['weight'] = item.get('cart_sold_weight', 0)
            sale_item['quantity'] = item.get('cart_sold_qty', 0)
            sale_items_data.append(sale_item)
        return sale_items_data

    def quick_checkout_dzd(self):
        if not self.cart_items: return
        if not self.verify_session_active(): return 
        client_id = self.get_valid_client_id()
        if client_id is None: 
            QMessageBox.warning(self, "Attention", "Veuillez sélectionner un client valide.")
            return

        total_brut = sum(float(item.get('cart_line_total') or 0) for item in self.cart_items)
        discount_val = 0.0 
        net = total_brut
        
        confirm = QMessageBox.question(self, "Confirmation de la Vente", 
                                       f"Voulez-vous vraiment valider cette vente d'un total de {net:,.2f} DA ?", 
                                       QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.No:
            return
            
        prompt_text = f"Montant Reçu (Acompte / Le reste sera réservé)\nNet à payer: {net:,.2f} DA"
        pad = VirtualNumpad(prompt_text, allow_decimal=True, initial_value=net, parent=self)
        
        if pad.exec() == QDialog.Accepted:
            val_str = pad.get_value()
            if not val_str: return
            paid_amount = float(val_str)
            if paid_amount > net: paid_amount = net 

            if paid_amount < net and len(self.cart_items) > 1:
                dist_dialog = PaymentDistributionDialog(self.cart_items, paid_amount, self)
                if dist_dialog.exec() != QDialog.Accepted:
                    return 
            elif paid_amount < net and len(self.cart_items) == 1:
                self.cart_items[0]['allocated_payment'] = paid_amount
                self.cart_items[0]['item_status'] = "RÉSERVÉ"
            else:
                for item in self.cart_items:
                    item['allocated_payment'] = float(item.get('cart_line_total', 0))
                    item['item_status'] = "LIVRÉ"
            
            items_for_db = self._prepare_sale_items()
            
            success, sale_id = self.manager.sales.create_sale_transaction(
                client_id=client_id, items=items_for_db, discount=discount_val, paid_amount=paid_amount 
            )
            
            if success:
                if paid_amount > 0:
                    self.manager.cash_box.add_transaction(
                        location_id=self.session_info['location_id'], currency_id=1, amount=paid_amount,
                        transaction_type='SALE', description=f"Vente Directe #{sale_id}", session_id=self.session_info['id'], related_sale_id=int(sale_id)
                    )
                
                self.reset_pos(keep_client_id=client_id)
            else:
                # 🟢 إظهار الخطأ في حال فشل البيع لأي سبب بدلاً من التوقف الصامت
                QMessageBox.critical(self, "Erreur Système", f"La vente a échoué !\nDétails: {sale_id}")
                
        self.inp_barcode.setFocus()

    def checkout(self):
        if not self.cart_items: return
        if not self.verify_session_active(): return 
        client_id = self.get_valid_client_id()
        if client_id is None: 
            QMessageBox.warning(self, "Attention", "Veuillez sélectionner un client valide.")
            return
            
        total_brut = sum(float(item.get('cart_line_total') or 0) for item in self.cart_items)
        discount_val = 0.0 
        net = total_brut
        
        currencies = self.manager.currencies.get_all_currencies()
        items_for_multi_curr = self._prepare_sale_items()
        
        dlg = MultiCurrencyPaymentDialog(net_to_pay_base=net, discount_base=discount_val, currencies=currencies, manager=self.manager, client_id=client_id, cart_items=items_for_multi_curr, parent=self)
        
        if dlg.exec():
            payments_dict, total_paid, extra_discount = dlg.get_result()
            if not self.verify_session_active(): return 
            
            final_net = max(0, net - extra_discount)

            if total_paid < final_net and len(self.cart_items) > 1:
                dist_dialog = PaymentDistributionDialog(self.cart_items, total_paid, self)
                if dist_dialog.exec() != QDialog.Accepted:
                    return 
            elif total_paid < final_net and len(self.cart_items) == 1:
                self.cart_items[0]['allocated_payment'] = total_paid
                self.cart_items[0]['item_status'] = "RÉSERVÉ"
            else:
                for item in self.cart_items:
                    item['allocated_payment'] = float(item.get('cart_line_total', 0))
                    item['item_status'] = "LIVRÉ"

            items_for_db = self._prepare_sale_items()

            success, sale_id = self.manager.sales.create_sale_transaction(
                client_id=client_id, 
                items=items_for_db, 
                discount=discount_val + extra_discount, 
                paid_amount=total_paid
            )
            
            if success:
                for curr_id, p in payments_dict.items():
                    self.manager.cash_box.add_transaction(
                        location_id=self.session_info['location_id'], currency_id=curr_id, amount=p['amount'],
                        transaction_type='SALE', description=f"Vente #{sale_id} ({p['code']})", session_id=self.session_info['id'], related_sale_id=int(sale_id)
                    )
                
                self.reset_pos(keep_client_id=client_id)
            else:
                QMessageBox.critical(self, "Erreur Système", f"La vente a échoué !\nDétails: {sale_id}")
                
        self.inp_barcode.setFocus()

    def checkout(self):
        if not self.cart_items: return
        if not self.verify_session_active(): return 
        client_id = self.get_valid_client_id()
        if client_id is None: 
            QMessageBox.warning(self, "Attention", "Veuillez sélectionner un client valide.")
            return
            
        total_brut = sum(float(item.get('cart_line_total') or 0) for item in self.cart_items)
        discount_val = 0.0 
        net = total_brut
        
        currencies = self.manager.currencies.get_all_currencies()
        items_for_multi_curr = self._prepare_sale_items()
        
        dlg = MultiCurrencyPaymentDialog(net_to_pay_base=net, discount_base=discount_val, currencies=currencies, manager=self.manager, client_id=client_id, cart_items=items_for_multi_curr, parent=self)
        
        if dlg.exec():
            payments_dict, total_paid, extra_discount = dlg.get_result()
            if not self.verify_session_active(): return 
            
            final_net = max(0, net - extra_discount)

            if total_paid < final_net and len(self.cart_items) > 1:
                dist_dialog = PaymentDistributionDialog(self.cart_items, total_paid, self)
                if dist_dialog.exec() != QDialog.Accepted:
                    return 
            elif total_paid < final_net and len(self.cart_items) == 1:
                self.cart_items[0]['allocated_payment'] = total_paid
                self.cart_items[0]['item_status'] = "RÉSERVÉ"
            else:
                for item in self.cart_items:
                    item['allocated_payment'] = float(item.get('cart_line_total', 0))
                    item['item_status'] = "LIVRÉ"

            items_for_db = self._prepare_sale_items()

            success, sale_id = self.manager.sales.create_sale_transaction(
                client_id=client_id, 
                items=items_for_db, 
                discount=discount_val + extra_discount, 
                paid_amount=total_paid
            )
            
            if success:
                for curr_id, p in payments_dict.items():
                    self.manager.cash_box.add_transaction(
                        location_id=self.session_info['location_id'], currency_id=curr_id, amount=p['amount'],
                        transaction_type='SALE', description=f"Vente #{sale_id} ({p['code']})", session_id=self.session_info['id'], related_sale_id=int(sale_id)
                    )
                
                # 🟢 تمت إزالة رسالة طباعة الفاتورة من هنا، سيتم تفريغ السلة مباشرة
                self.reset_pos(keep_client_id=client_id)
                
        self.inp_barcode.setFocus()

    def reset_pos(self, keep_client_id=None):
        self.cart_items = []
        self.raw_discount_val = 0.0
        self.update_discount_btn_text()
        self.combo_disc_type.setCurrentIndex(0) 
        self.calculated_discount_amount = 0.0
        self.refresh_cart()
        
        self.load_clients(keep_client_id=keep_client_id)
        self.inp_barcode.setFocus()

    def request_close(self):
        try:
            current_role = "Sales"
            user_data = self.manager.users.get_user_by_id(self.session_info['user_id'])
            if user_data: current_role = user_data['role']

            dlg = CloseSessionDialog(self.manager, self.session_info['id'], current_role, self)
            if dlg.exec():
                counts_dict, notes = dlg.get_data()
                self.on_close_session(self.session_info['id'], counts_dict, notes)
        except Exception as e: QMessageBox.critical(self, "Error", f"Closure Error: {e}")