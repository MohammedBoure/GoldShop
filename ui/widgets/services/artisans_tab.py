# ui/widgets/services/artisans_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox,
    QMessageBox, QSplitter, QLabel, QFrame, QDialog, QComboBox,
    QDoubleSpinBox, QDateEdit
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime
import math
import re
from database.system_logger import active_user_id
from ui.deferred_loading import defer_initial_load
from .repairs_dialog import TopTouchDialog
# ============================================================
# Dialog: Payer Artisan
# ============================================================
class ArtisanPaymentDialog(TopTouchDialog):
    def __init__(self, artisan_name, balances_text, locations, currencies, parent=None):
        # تمرير العرض 500 ليكون مريحاً للمس
        super().__init__(parent, width=500)
        self.setWindowTitle(f"Payer Artisan: {artisan_name}")
        self.currencies = currencies

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        # 🟢 تحسين شكل مربع الديون الحالية ليكون بارزاً
        lbl_info = QLabel(f"Dettes Actuelles :\n{balances_text}")
        lbl_info.setStyleSheet("""
            font-weight: bold;
            color: #c0392b;
            font-size: 16px;
            background-color: white;
            padding: 15px;
            border: 1px solid #dcdde1;
            border-radius: 8px;
        """)
        lbl_info.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_info)

        form = QFormLayout()
        form.setVerticalSpacing(15)
        form.setLabelAlignment(Qt.AlignRight)

        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(-10000000, 10000000)
        self.spin_amount.setValue(0)

        self.combo_source = QComboBox()
        for loc in locations:
            self.combo_source.addItem(f"{loc['name']} ({loc['type']})", loc['id'])

        self.combo_currency = QComboBox()
        for curr in self.currencies:
            self.combo_currency.addItem(curr['code'], curr['id'])

        self.combo_currency.currentIndexChanged.connect(self.update_spinbox_suffix)

        self.inp_note = QLineEdit()
        self.inp_note.setPlaceholderText("Notes (optionnel)")

        # دالة صغيرة لتنسيق النصوص (Labels)
        def add_styled_row(label_text, widget):
            lbl = QLabel(label_text)
            lbl.setStyleSheet("font-weight: bold; color: #7f8c8d; font-size: 15px;")
            form.addRow(lbl, widget)

        add_styled_row("Devise / Métal :", self.combo_currency)
        add_styled_row("Montant / Poids :", self.spin_amount)
        add_styled_row("Source (Caisse) :", self.combo_source)
        add_styled_row("Note :", self.inp_note)

        layout.addLayout(form)
        layout.addStretch()

        # 🟢 الأزرار السفلية (إلغاء، لوحة مفاتيح، تأكيد)
        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)

        self.btn_cancel = QPushButton("Annuler")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.setFixedHeight(45)
        self.btn_cancel.setStyleSheet("background-color: #95a5a6; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_kb = QPushButton("⌨️ Clavier")
        self.btn_kb.setCursor(Qt.PointingHandCursor)
        self.btn_kb.setFixedHeight(45)
        self.btn_kb.setStyleSheet("background-color: #34495e; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_kb.clicked.connect(self.show_virtual_keyboard)

        self.btn_confirm = QPushButton("Confirmer le Paiement")
        self.btn_confirm.setCursor(Qt.PointingHandCursor)
        self.btn_confirm.setFixedHeight(45)
        self.btn_confirm.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; padding: 10px; border-radius: 5px; font-size: 14px;")
        self.btn_confirm.clicked.connect(self.accept)

        btn_box.addWidget(self.btn_cancel)
        btn_box.addWidget(self.btn_kb)
        btn_box.addWidget(self.btn_confirm, stretch=1)
        layout.addLayout(btn_box)

        self.update_spinbox_suffix()

    def update_spinbox_suffix(self):
        curr_code = self.combo_currency.currentText()
        if curr_code in ['OR', 'ARG']:
            self.spin_amount.setSuffix(" g")
            self.spin_amount.setDecimals(3)
        else:
            self.spin_amount.setSuffix(" DA")
            self.spin_amount.setDecimals(2)

    def get_data(self):
        return {
            'amount': self.spin_amount.value(),
            'source_id': self.combo_source.currentData(),
            'currency_id': self.combo_currency.currentData(),
            'currency_code': self.combo_currency.currentText(),
            'note': self.inp_note.text()
        }

    def accept(self):
        amount = float(self.spin_amount.value() or 0)
        if not math.isfinite(amount) or amount <= 0:
            QMessageBox.warning(self, "Attention", "Le montant ou poids doit etre superieur a zero.")
            return
        if not self.combo_currency.currentData():
            QMessageBox.warning(self, "Attention", "Veuillez selectionner une devise ou un metal.")
            return
        if not self.combo_source.currentData():
            QMessageBox.warning(self, "Attention", "Veuillez selectionner une caisse.")
            return
        super().accept()

class ArtisansTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.selected_artisan_id = None
        self.selected_artisan_name = ""
        self.editing_artisan_id = None
        self.editing_artisan_data = None
        self.all_artisans = []
        self.filtered_artisans = []
        self.current_page = 1
        self.page_size = 50
        self.total_pages = 1
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        splitter = QSplitter(Qt.Horizontal)

        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Rechercher nom, telephone ou specialite")
        self.search_input.textChanged.connect(self.apply_artisan_filter)
        left_layout.addWidget(self.search_input)

        self.table_artisans = QTableWidget()
        self.table_artisans.setColumnCount(4)
        self.table_artisans.setHorizontalHeaderLabels(["Nom", "Or (g)", "Argent 🥈 (g)", "Espèces (DA)"])
        self.table_artisans.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_artisans.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table_artisans.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_artisans.clicked.connect(self.on_artisan_click)

        left_layout.addWidget(QLabel("<b>Liste des Artisans</b>"))
        left_layout.addWidget(self.table_artisans)

        pagination_layout = QHBoxLayout()
        self.btn_prev_page = QPushButton("Precedent")
        self.btn_next_page = QPushButton("Suivant")
        self.lbl_page_info = QLabel("Page 1 / 1")
        self.btn_prev_page.clicked.connect(self.prev_page)
        self.btn_next_page.clicked.connect(self.next_page)
        pagination_layout.addWidget(self.btn_prev_page)
        pagination_layout.addWidget(self.lbl_page_info)
        pagination_layout.addWidget(self.btn_next_page)
        pagination_layout.addStretch()
        left_layout.addLayout(pagination_layout)

        self.grp_artisan = QGroupBox("Nouveau Artisan")
        form_layout = QFormLayout(self.grp_artisan)
        self.inp_name = QLineEdit(); self.inp_name.setPlaceholderText("Nom")
        self.inp_phone = QLineEdit(); self.inp_phone.setPlaceholderText("Tél")
        self.inp_spec = QLineEdit(); self.inp_spec.setPlaceholderText("Spécialité")
        self.btn_save = QPushButton("Ajouter")
        self.btn_save.setIcon(qta.icon("fa5s.plus", color="white"))
        self.btn_save.setStyleSheet("background-color: #27ae60; color: white;")
        self.btn_save.clicked.connect(self.save_artisan)
        self.btn_cancel_edit = QPushButton("Annuler modification")
        self.btn_cancel_edit.clicked.connect(self.cancel_edit)
        self.btn_cancel_edit.setVisible(False)

        form_layout.addRow("Nom:", self.inp_name)
        form_layout.addRow("Tél:", self.inp_phone)
        form_layout.addRow("Spécialité:", self.inp_spec)
        form_layout.addRow(self.btn_save)
        form_layout.addRow(self.btn_cancel_edit)
        left_layout.addWidget(self.grp_artisan)

        artisan_actions = QHBoxLayout()
        self.btn_edit = QPushButton("Modifier")
        self.btn_delete = QPushButton("Supprimer")
        self.btn_edit.setEnabled(False)
        self.btn_delete.setEnabled(False)
        self.btn_edit.clicked.connect(self.start_edit_artisan)
        self.btn_delete.clicked.connect(self.delete_artisan)
        artisan_actions.addWidget(self.btn_edit)
        artisan_actions.addWidget(self.btn_delete)
        left_layout.addLayout(artisan_actions)

        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self.lbl_history_title = QLabel("Sélectionnez un artisan")
        self.lbl_history_title.setStyleSheet("font-size: 14px; font-weight: bold; padding: 5px;")
        self.lbl_history_title.setAlignment(Qt.AlignCenter)
        right_layout.addWidget(self.lbl_history_title)

        filter_group = QGroupBox("Filtre par Période")
        filter_layout = QHBoxLayout(filter_group)
        filter_layout.setContentsMargins(10, 10, 10, 10)

        current_year = datetime.date.today().year
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate(current_year, 1, 1))

        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())

        btn_apply_filter = QPushButton(" Appliquer")
        btn_apply_filter.setIcon(qta.icon("fa5s.filter", color="white"))
        btn_apply_filter.setStyleSheet("background-color: #2980b9; color: white; padding: 5px 10px;")
        btn_apply_filter.clicked.connect(lambda: self.load_artisan_history(self.selected_artisan_id))

        btn_refresh = QPushButton(" Actualiser")
        btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="white"))
        btn_refresh.setStyleSheet("background-color: #8e44ad; color: white; padding: 5px 10px;")
        btn_refresh.clicked.connect(self.refresh_all_data)

        filter_layout.addWidget(QLabel("Du:"))
        filter_layout.addWidget(self.date_from)
        filter_layout.addWidget(QLabel("Au:"))
        filter_layout.addWidget(self.date_to)
        filter_layout.addWidget(btn_apply_filter)
        filter_layout.addWidget(btn_refresh)
        filter_layout.addStretch()
        right_layout.addWidget(filter_group)

        self.table_history = QTableWidget()
        cols = ["Date", "Type", "Poids Métal (g)", "Montant (DA)", "Description"]
        self.table_history.setColumnCount(len(cols))
        self.table_history.setHorizontalHeaderLabels(cols)
        self.table_history.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_history.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        right_layout.addWidget(self.table_history)

        actions_layout = QHBoxLayout()
        self.btn_pay = QPushButton("Effectuer un Règlement (Or/Argent/DA)")
        self.btn_pay.setIcon(qta.icon("fa5s.hand-holding-usd", color="white"))
        self.btn_pay.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold; padding: 8px;")
        self.btn_pay.clicked.connect(self.action_pay_artisan)
        self.btn_pay.setEnabled(False)

        actions_layout.addStretch()
        actions_layout.addWidget(self.btn_pay)
        right_layout.addLayout(actions_layout)

        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

        main_layout.addWidget(splitter)
        defer_initial_load(self, self.refresh_all_data)

    def refresh_all_data(self):
        self.load_artisans_list()
        if self.selected_artisan_id:
            self.load_artisan_history(self.selected_artisan_id)

    def load_artisans_list(self):
        all_suppliers = self.manager.suppliers.get_all_suppliers()
        self.all_artisans = [s for s in all_suppliers if s.get('supplier_type') in ['ARTISAN', 'BOTH']]
        self.apply_artisan_filter(reset_page=False)

    def apply_artisan_filter(self, _text=None, reset_page=True):
        if reset_page:
            self.current_page = 1
        query = self.search_input.text().strip().lower()
        self.filtered_artisans = [
            artisan for artisan in self.all_artisans
            if not query or query in " ".join(
                str(artisan.get(key, "") or "").lower()
                for key in ("name", "phone", "specialization")
            )
        ]
        self.total_pages = max(1, math.ceil(len(self.filtered_artisans) / self.page_size))
        self.current_page = min(max(self.current_page, 1), self.total_pages)
        self.render_artisans_page()

    def render_artisans_page(self):
        self.table_artisans.setRowCount(0)
        start = (self.current_page - 1) * self.page_size
        artisans = self.filtered_artisans[start:start + self.page_size]
        for row, art in enumerate(artisans):
            self.table_artisans.insertRow(row)
            self.table_artisans.setItem(row, 0, QTableWidgetItem(art['name']))

            balances = self.manager.suppliers.get_supplier_current_balances(art['id'])

            gold_bal = 0.0
            silver_bal = 0.0
            money_bal = 0.0

            for b in balances:
                name = str(b.get('name', '')).upper()
                if b['type'] == 'METAL':
                    if 'ARG' in name:
                        silver_bal += float(b['balance'])
                    else:
                        gold_bal += float(b['balance'])
                else:
                    money_bal += float(b['balance'])

            item_gold = QTableWidgetItem(f"{gold_bal:.2f}")
            item_gold.setTextAlignment(Qt.AlignCenter)
            if gold_bal > 0.001: item_gold.setForeground(QColor("#c0392b"))
            elif gold_bal < -0.001: item_gold.setForeground(QColor("#27ae60"))
            self.table_artisans.setItem(row, 1, item_gold)

            item_silver = QTableWidgetItem(f"{silver_bal:.2f}")
            item_silver.setTextAlignment(Qt.AlignCenter)
            if silver_bal > 0.001: item_silver.setForeground(QColor("#c0392b"))
            elif silver_bal < -0.001: item_silver.setForeground(QColor("#27ae60"))
            self.table_artisans.setItem(row, 2, item_silver)

            item_money = QTableWidgetItem(f"{money_bal:,.2f}")
            item_money.setTextAlignment(Qt.AlignCenter)
            if money_bal > 0.01: item_money.setForeground(QColor("#c0392b"))
            elif money_bal < -0.01: item_money.setForeground(QColor("#27ae60"))
            self.table_artisans.setItem(row, 3, item_money)

            art['balances_text'] = f"Or: {gold_bal:.2f}g | Argent: {silver_bal:.2f}g | DA: {money_bal:,.2f}"
            self.table_artisans.item(row, 0).setData(Qt.UserRole, art)
        self.lbl_page_info.setText(f"Page {self.current_page} / {self.total_pages}")
        self.btn_prev_page.setEnabled(self.current_page > 1)
        self.btn_next_page.setEnabled(self.current_page < self.total_pages)

    def prev_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            self.render_artisans_page()

    def next_page(self):
        if self.current_page < self.total_pages:
            self.current_page += 1
            self.render_artisans_page()

    def on_artisan_click(self):
        row = self.table_artisans.currentRow()
        if row < 0: return

        data = self.table_artisans.item(row, 0).data(Qt.UserRole)
        self.selected_artisan_id = data['id']
        self.selected_artisan_name = data['name']

        self.lbl_history_title.setText(f"Historique: {self.selected_artisan_name}")
        self.btn_pay.setEnabled(True)
        self.btn_edit.setEnabled(True)
        self.btn_delete.setEnabled(True)
        self.load_artisan_history(self.selected_artisan_id)

    def load_artisan_history(self, artisan_id):
        if not artisan_id: return
        self.table_history.setRowCount(0)

        d_start = self.date_from.date().toPython()
        d_end = self.date_to.date().toPython()

        history = self.manager.suppliers.get_supplier_history(artisan_id, d_start, d_end)

        for row, trans in enumerate(history):
            self.table_history.insertRow(row)
            d = trans['transaction_date']
            if isinstance(d, datetime.datetime): d = d.strftime("%Y-%m-%d %H:%M")
            self.table_history.setItem(row, 0, QTableWidgetItem(str(d)))

            t_type = str(trans.get('type', ''))
            display_type = "📥 ACHAT" if "PURCHASE" in t_type else ("📤 PAIEMENT" if "PAYMENT" in t_type else "↩️ RETOUR")
            type_item = QTableWidgetItem(display_type)
            if "PURCHASE" in t_type: type_item.setForeground(QColor("#d35400"))
            elif "PAYMENT" in t_type: type_item.setForeground(QColor("#27ae60"))
            self.table_history.setItem(row, 1, type_item)

            weight_delta = float(trans.get('weight_delta') or 0)
            money_delta = float(trans.get('money_delta') or 0)
            asset_name = str(trans.get('asset_name', 'DA')).upper()
            metal_id = trans.get('resolved_metal_type_id') or trans.get('metal_type_id')
            asset_type = 'METAL' if abs(weight_delta) > 0.000001 else 'CURRENCY'
            sign_amount = weight_delta if asset_type == 'METAL' else money_delta

            w_item = QTableWidgetItem("-")
            m_item = QTableWidgetItem("-")
            w_item.setTextAlignment(Qt.AlignCenter)
            m_item.setTextAlignment(Qt.AlignCenter)

            # 🟢 تعديل العرض ليكتب اسم المعدن (فضة أم ذهب) بشكل صريح وبدون لبس
            if asset_type == 'METAL':
                display_name = "Argent 🥈" if (metal_id in [6, 7] or 'ARG' in asset_name) else "Or 🟡"
                w_item.setText(f"{sign_amount:+.2f} g ({display_name})")
                w_item.setForeground(QColor("#c0392b") if sign_amount > 0 else QColor("#27ae60"))
            else:
                m_item.setText(f"{sign_amount:+,.2f} DA".replace(",", " "))
                m_item.setForeground(QColor("#c0392b") if sign_amount > 0 else QColor("#27ae60"))

            self.table_history.setItem(row, 2, w_item)
            self.table_history.setItem(row, 3, m_item)
            self.table_history.setItem(row, 4, QTableWidgetItem(trans.get('description', '')))

    def action_pay_artisan(self):
        if not self.selected_artisan_id: return

        locs = self.manager.treasury.get_all_locations(only_active=True)
        currs = self.manager.currencies.get_all_currencies()

        art_data = self.table_artisans.item(self.table_artisans.currentRow(), 0).data(Qt.UserRole)
        balances_text = art_data.get('balances_text', "")

        dlg = ArtisanPaymentDialog(self.selected_artisan_name, balances_text, locs, currs, self)

        if dlg.exec():
            data = dlg.get_data()
            amount = float(data.get('amount') or 0)
            if not math.isfinite(amount) or amount <= 0:
                QMessageBox.warning(self, "Attention", "Le montant ou poids doit etre superieur a zero.")
                return
            if not data.get('source_id') or not data.get('currency_id'):
                QMessageBox.warning(self, "Attention", "Veuillez selectionner une source et une devise.")
                return

            try:
                transaction_mode = 'METAL' if data['currency_code'] in ['OR', 'ARG'] else 'MONEY'

                settlement_data = {
                    'items': [{
                        'mode': transaction_mode,
                        'source_id': data['currency_id'],
                        'source_name': data['currency_code'],
                        'value': amount,
                        'paid_value': amount,
                        'note': data.get('note', '')
                    }],
                    'coffre_id': data['source_id'],
                    'apply_to_coffre': True,
                    'is_purchase': False
                }

                operator_id = active_user_id.get()
                if not operator_id:
                    QMessageBox.warning(
                        self, "Erreur", "Une session utilisateur authentifiee est requise."
                    )
                    return
                success, msg = self.manager.supplier_operations.process_atomic_settlement(
                    self.selected_artisan_id,
                    settlement_data,
                    operator_id,
                    artisan_compatibility=True,
                )

                if success:
                    self.load_artisans_list()
                    self.load_artisan_history(self.selected_artisan_id)
                    QMessageBox.information(self, "Succes", "Paiement artisan enregistre.")
                else:
                    QMessageBox.warning(self, "Erreur", msg)

            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Erreur lors du paiement: {e}")

    def _valid_artisan_form(self):
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Attention", "Nom obligatoire")
            return None
        phone = self.inp_phone.text().strip()
        if phone and not re.fullmatch(r"[+0-9()\-\s.]{3,30}", phone):
            QMessageBox.warning(self, "Attention", "Numero de telephone invalide.")
            return None
        return name, phone, self.inp_spec.text().strip()

    def _update_artisan_metadata(self, artisan_id, specialization):
        with self.manager.db.get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE Suppliers SET supplier_type='ARTISAN', specialization=%s WHERE id=%s",
                           (specialization, artisan_id))
            conn.commit()

    def save_artisan(self):
        fields = self._valid_artisan_form()
        if not fields:
            return
        name, phone, specialization = fields

        try:
            if self.editing_artisan_id:
                data = self.editing_artisan_data or {}
                sid = self.editing_artisan_id
                saved = self.manager.suppliers.update_supplier(
                    sid,
                    name,
                    phone,
                    "",
                    data.get('base_metal_type_id') or 1,
                    float(data.get('initial_balance_gold') or 0),
                    float(data.get('initial_balance_money') or 0),
                    float(data.get('initial_balance_silver') or 0),
                )
            else:
                sid = self.manager.suppliers.add_supplier(name, phone, "", 1, 0, 0, 0)
                saved = bool(sid)
            if sid:
                if not saved:
                    QMessageBox.warning(self, "Erreur", "Impossible de modifier l'artisan.")
                    return
                self._update_artisan_metadata(sid, specialization)
                is_edit = self.editing_artisan_id is not None
                self.cancel_edit()
                self.load_artisans_list()
                message = "Artisan modifie." if is_edit else "Artisan ajoute."
                QMessageBox.information(self, "Succes", message)
            else:
                QMessageBox.warning(self, "Erreur", "Impossible d'ajouter l'artisan.")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def start_edit_artisan(self):
        row = self.table_artisans.currentRow()
        if row < 0:
            return
        data = self.table_artisans.item(row, 0).data(Qt.UserRole)
        self.editing_artisan_id = data['id']
        self.editing_artisan_data = data
        self.inp_name.setText(data.get('name', ''))
        self.inp_phone.setText(data.get('phone', '') or '')
        self.inp_spec.setText(data.get('specialization', '') or '')
        self.grp_artisan.setTitle("Modifier Artisan")
        self.btn_save.setText("Enregistrer")
        self.btn_cancel_edit.setVisible(True)

    def cancel_edit(self):
        self.editing_artisan_id = None
        self.editing_artisan_data = None
        self.inp_name.clear()
        self.inp_phone.clear()
        self.inp_spec.clear()
        self.grp_artisan.setTitle("Nouveau Artisan")
        self.btn_save.setText("Ajouter")
        self.btn_cancel_edit.setVisible(False)

    def delete_artisan(self):
        if not self.selected_artisan_id:
            return
        response = QMessageBox.question(
            self,
            "Confirmation",
            f"Supprimer l'artisan {self.selected_artisan_name} ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if response != QMessageBox.Yes:
            return
        if not self.manager.suppliers.delete_supplier(self.selected_artisan_id):
            QMessageBox.warning(self, "Erreur", "Suppression refusee: des operations sont liees a cet artisan.")
            return
        self.selected_artisan_id = None
        self.selected_artisan_name = ""
        self.btn_pay.setEnabled(False)
        self.btn_edit.setEnabled(False)
        self.btn_delete.setEnabled(False)
        self.lbl_history_title.setText("Selectionnez un artisan")
        self.table_history.setRowCount(0)
        self.cancel_edit()
        self.load_artisans_list()
        QMessageBox.information(self, "Succes", "Artisan supprime.")
