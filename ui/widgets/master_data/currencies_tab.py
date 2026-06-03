# ui/widgets/master_data/currencies_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, QMessageBox,
    QDoubleSpinBox, QCheckBox
)
from PySide6.QtCore import Qt
import qtawesome as qta
from ui.deferred_loading import defer_initial_load

class CurrenciesTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.current_currency_data = None
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # --- Tableau (Gauche) ---
        table_layout = QVBoxLayout()
        
        btn_layout = QHBoxLayout()
        self.btn_refresh = QPushButton("Actualiser")
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.clicked.connect(self.load_data)

        btn_layout.addWidget(self.btn_refresh)
        btn_layout.addStretch()
        
        table_layout.addLayout(btn_layout)

        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["Code", "Nom", "Symbole", "Taux (Change)", "Principal?", "Etat"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.clicked.connect(self.on_table_click)
        
        table_layout.addWidget(self.table)
        
        # --- Formulaire (Droite) ---
        form_container = QGroupBox("Gestion des Devises")
        form_container.setFixedWidth(350)
        form_layout = QVBoxLayout(form_container)
        
        form = QFormLayout()
        form.setVerticalSpacing(15)
        
        self.inp_code = QLineEdit()
        self.inp_code.setPlaceholderText("Ex: USD, EUR, DZD")
        self.inp_code.setMaxLength(5)
        
        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("Ex: Dollar Américain")
        
        self.inp_symbol = QLineEdit()
        self.inp_symbol.setPlaceholderText("Ex: $, €")
        self.inp_symbol.setMaxLength(5)
        
        self.inp_rate = QDoubleSpinBox()
        self.inp_rate.setRange(0, 1000000)
        self.inp_rate.setDecimals(4)
        self.inp_rate.setValue(1.0000)
        self.inp_rate.setToolTip("Combien vaut 1 unité de cette devise en devise de base ?")
        
        self.chk_base = QCheckBox("Définir comme devise principale")
        self.chk_base.setToolTip("Cocher ceci rendra cette devise la référence (Taux = 1.0)")

        form.addRow("Code (ISO):", self.inp_code)
        form.addRow("Nom:", self.inp_name)
        form.addRow("Symbole:", self.inp_symbol)
        form.addRow("Taux de Change:", self.inp_rate)
        form.addRow("", self.chk_base)
        
        form_layout.addLayout(form)
        
        self.btn_save = QPushButton("Enregistrer / Mettre à jour")
        self.btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        self.btn_save.setProperty("class", "btn_primary")
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.clicked.connect(self.save_currency)
        
        self.btn_clear = QPushButton("Nouveau / Annuler")
        self.btn_clear.clicked.connect(self.clear_form)

        self.btn_remove = QPushButton("Desactiver / Supprimer")
        self.btn_remove.setIcon(qta.icon("fa5s.trash-alt", color="white"))
        self.btn_remove.setCursor(Qt.PointingHandCursor)
        self.btn_remove.setEnabled(False)
        self.btn_remove.setStyleSheet(
            "background-color: #c0392b; color: white; font-weight: bold; padding: 8px;"
            "border-radius: 6px;"
        )
        self.btn_remove.clicked.connect(self.remove_currency)
        
        self.current_edit_id = None 

        form_layout.addSpacing(20)
        form_layout.addWidget(self.btn_save)
        form_layout.addWidget(self.btn_clear)
        form_layout.addWidget(self.btn_remove)
        form_layout.addStretch()

        layout.addLayout(table_layout, stretch=1)
        layout.addWidget(form_container)
        
        defer_initial_load(self, self.load_data)

    def load_data(self):
        self.table.setRowCount(0)
        currencies = self.manager.currencies.get_all_currencies(include_inactive=True)
        
        for row_idx, curr in enumerate(currencies):
            self.table.insertRow(row_idx)
            
            self.table.setItem(row_idx, 0, QTableWidgetItem(str(curr['code'])))
            self.table.setItem(row_idx, 1, QTableWidgetItem(str(curr['name'])))
            self.table.setItem(row_idx, 2, QTableWidgetItem(str(curr['symbol'])))
            
            rate_item = QTableWidgetItem(f"{curr['exchange_rate']:.4f}")
            rate_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_idx, 3, rate_item)
            
            is_base = "OUI" if curr['is_base'] else "-"
            base_item = QTableWidgetItem(is_base)
            base_item.setTextAlignment(Qt.AlignCenter)
            if curr['is_base']:
                base_item.setBackground(Qt.yellow)
                base_item.setForeground(Qt.black)
            
            base_item.setData(Qt.UserRole, curr)
            self.table.setItem(row_idx, 4, base_item)

            is_active = bool(curr.get('is_active', True))
            status_item = QTableWidgetItem("ACTIVE" if is_active else "INACTIVE")
            status_item.setTextAlignment(Qt.AlignCenter)
            status_item.setData(Qt.UserRole, curr)
            if not is_active:
                status_item.setForeground(Qt.gray)
                for col in range(5):
                    item = self.table.item(row_idx, col)
                    if item:
                        item.setForeground(Qt.gray)
            self.table.setItem(row_idx, 5, status_item)

    def save_currency(self):
        code = self.inp_code.text().strip().upper()
        name = self.inp_name.text().strip()
        symbol = self.inp_symbol.text().strip()
        rate = self.inp_rate.value()
        is_base = self.chk_base.isChecked()
        
        if not code or not name:
            QMessageBox.warning(self, "Attention", "Code et Nom sont obligatoires.")
            return

        try:
            if self.current_edit_id:
                # ✅ استخدام الدالة الشاملة الجديدة للتحديث
                success = self.manager.currencies.update_currency(
                    self.current_edit_id, name, symbol, rate, is_base
                )
                if success:
                    pass
                else:
                    QMessageBox.warning(self, "Erreur", "Erreur lors de la mise à jour.")
            else:
                # إضافة عملة جديدة
                if self.manager.currencies.add_currency(code, name, symbol, rate, is_base):
                    QMessageBox.information(self, "Succès", "Devise ajoutée avec succès.")
                else:
                    QMessageBox.warning(self, "Erreur", "Erreur lors de l'ajout (Code existe peut-être déjà).")
            
            self.clear_form()
            self.load_data()
            
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur:\n{e}")

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        item = self.table.item(row, 4) 
        data = item.data(Qt.UserRole)
        
        if data:
            self.current_edit_id = data['id']
            self.current_currency_data = data
            self.inp_code.setText(data['code'])
            self.inp_code.setReadOnly(True) 
            self.inp_name.setText(data['name'])
            self.inp_symbol.setText(data['symbol'])
            self.inp_rate.setValue(float(data['exchange_rate']))
            self.chk_base.setChecked(bool(data['is_base']))
            
            if bool(data['is_base']) or data['code'] == 'DZD':
                self.inp_rate.setEnabled(False) 
            else:
                self.inp_rate.setEnabled(True)

            self.btn_save.setText("Mettre à jour")
            if hasattr(self, "btn_remove"):
                self.btn_remove.setEnabled(True)

    def _selected_currency_data(self):
        if self.current_currency_data:
            return self.current_currency_data
        row = self.table.currentRow()
        if row < 0:
            return None
        for column in (5, 4):
            item = self.table.item(row, column)
            if item:
                data = item.data(Qt.UserRole)
                if data:
                    return data
        return None

    def _ask_currency_removal_mode(self, currency):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Retirer la devise")
        box.setText(f"Que voulez-vous faire avec la devise {currency.get('code')} ?")
        box.setInformativeText(
            "Desactiver: la devise disparait des nouveaux choix, mais l'historique reste.\n"
            "Supprimer: toutes les operations liees a cette devise seront supprimees avant la devise."
        )
        deactivate_btn = box.addButton("Desactiver seulement", QMessageBox.AcceptRole)
        purge_btn = box.addButton("Supprimer avec operations", QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked == deactivate_btn:
            return "deactivate"
        if clicked == purge_btn:
            return "purge"
        return None

    @staticmethod
    def _usage_summary(usage):
        if not usage:
            return "Aucune operation associee detectee."
        return "\n".join(f"- {row['label']}: {row['count']}" for row in usage)

    def _confirm_currency_removal(self, currency, mode, usage=None):
        code = currency.get('code')
        if mode == "deactivate":
            message = (
                f"Confirmer la desactivation de {code} ?\n\n"
                "La devise ne sera plus proposee dans les nouvelles operations, "
                "mais toutes les anciennes donnees resteront visibles dans l'historique."
            )
        else:
            message = (
                f"CONFIRMATION FINALE: supprimer {code} et toutes ses operations ?\n\n"
                f"{self._usage_summary(usage or [])}\n\n"
                "Cette action est irreversible."
            )
        answer = QMessageBox.question(
            self,
            "Confirmation requise",
            message,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return answer == QMessageBox.Yes

    def remove_currency(self):
        currency = self._selected_currency_data()
        if not currency:
            QMessageBox.warning(self, "Attention", "Selectionnez une devise d'abord.")
            return

        mode = self._ask_currency_removal_mode(currency)
        if not mode:
            return

        usage = self.manager.currencies.get_currency_usage(currency['id']) if mode == "purge" else []
        if not self._confirm_currency_removal(currency, mode, usage):
            return

        if mode == "deactivate":
            success, message = self.manager.currencies.deactivate_currency(currency['id'])
        else:
            success, message = self.manager.currencies.delete_currency_with_operations(currency['id'])

        if success:
            QMessageBox.information(self, "Succes", message)
            self.clear_form()
            self.load_data()
        else:
            QMessageBox.warning(self, "Erreur", message)

    def clear_form(self):
        self.current_edit_id = None
        self.current_currency_data = None
        self.inp_code.clear()
        self.inp_code.setReadOnly(False)
        self.inp_name.clear()
        self.inp_symbol.clear()
        self.inp_rate.setValue(1.0)
        self.inp_rate.setEnabled(True)
        self.chk_base.setChecked(False)
        self.btn_save.setText("Enregistrer")
        if hasattr(self, "btn_remove"):
            self.btn_remove.setEnabled(False)
    
    def refresh_data(self):
        self.load_data()
