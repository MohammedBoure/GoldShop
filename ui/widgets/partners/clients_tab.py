# ui/widgets/partners/clients_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QTextEdit, QLabel, QDialog, QTabWidget, QDateEdit,
    QDoubleSpinBox, QComboBox, QDialogButtonBox
)
from PySide6.QtCore import Qt, QTimer, QDate
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

from ui.deferred_loading import defer_initial_load
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)

# استيراد نافذة التفاصيل (تأكد من صحة المسار حسب مشروعك)

class ClientCreditEditorDialog(QDialog):
    def __init__(self, manager, parent=None, *, credit=None, selected_client=None):
        super().__init__(parent)
        self.manager = manager
        self.credit = credit or {}
        self.selected_client = selected_client or {}
        self.setWindowTitle("Crédit client")
        self.resize(560, 520)
        self._build_ui()
        self._load_clients()
        self._apply_values()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.combo_client = QComboBox()
        self.inp_client_name = QLineEdit()
        self.inp_client_name.setPlaceholderText("Nom client si nouveau")
        self.date_credit = QDateEdit(QDate.currentDate())
        self.date_credit.setCalendarPopup(True)
        self.inp_object = QLineEdit()
        self.inp_object.setPlaceholderText("Objet / description")
        self.spin_weight = QDoubleSpinBox()
        self.spin_weight.setRange(0, 1_000_000)
        self.spin_weight.setDecimals(3)
        self.spin_weight.setSuffix(" g")
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 1_000_000_000)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setSuffix(" DA")
        self.spin_paid = QDoubleSpinBox()
        self.spin_paid.setRange(0, 1_000_000_000)
        self.spin_paid.setDecimals(2)
        self.spin_paid.setSuffix(" DA")
        self.spin_remaining = QDoubleSpinBox()
        self.spin_remaining.setRange(0, 1_000_000_000)
        self.spin_remaining.setDecimals(2)
        self.spin_remaining.setSuffix(" DA")
        self.spin_remaining.setEnabled(False)
        self.txt_observation = QTextEdit()
        self.txt_observation.setMaximumHeight(80)
        for widget in (
            self.combo_client,
            self.inp_client_name,
            self.date_credit,
            self.inp_object,
            self.spin_weight,
            self.spin_amount,
            self.spin_paid,
            self.spin_remaining,
            self.txt_observation,
        ):
            apply_touch_input_defaults(widget)
        self.spin_amount.valueChanged.connect(self._update_remaining)
        self.spin_paid.valueChanged.connect(self._update_remaining)
        form.addRow("Client existant:", self.combo_client)
        form.addRow("Ou nouveau client:", self.inp_client_name)
        form.addRow("Date:", self.date_credit)
        form.addRow("Objet:", self.inp_object)
        form.addRow("Poids:", self.spin_weight)
        form.addRow("Montant:", self.spin_amount)
        form.addRow("Déjà versé:", self.spin_paid)
        form.addRow("Reste:", self.spin_remaining)
        form.addRow("Observation:", self.txt_observation)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _load_clients(self):
        self.combo_client.clear()
        self.combo_client.addItem("Nouveau client / non lie", None)
        try:
            clients = self.manager.clients.get_clients_paginated("", 1000, 0)
        except Exception:
            clients = []
        for client in clients or []:
            self.combo_client.addItem(client.get("name") or "", client)

    def _set_combo_client_id(self, client_id):
        if not client_id:
            return
        for index in range(self.combo_client.count()):
            data = self.combo_client.itemData(index) or {}
            if int(data.get("id") or 0) == int(client_id):
                self.combo_client.setCurrentIndex(index)
                return

    def _apply_values(self):
        client_id = self.credit.get("client_id") or self.selected_client.get("id")
        self._set_combo_client_id(client_id)
        self.inp_client_name.setText(
            self.credit.get("client_name")
            or self.selected_client.get("name")
            or ""
        )
        raw_date = str(self.credit.get("credit_date") or "")[:10]
        if raw_date:
            parsed = QDate.fromString(raw_date, "yyyy-MM-dd")
            if parsed.isValid():
                self.date_credit.setDate(parsed)
        self.inp_object.setText(str(self.credit.get("object_description") or ""))
        self.spin_weight.setValue(float(self.credit.get("weight_g") or 0))
        self.spin_amount.setValue(float(self.credit.get("amount_da") or 0))
        self.spin_paid.setValue(float(self.credit.get("paid_amount_da") or 0))
        self.txt_observation.setPlainText(str(self.credit.get("observation") or ""))
        self._update_remaining()

    def _update_remaining(self):
        self.spin_remaining.setValue(max(0.0, self.spin_amount.value() - self.spin_paid.value()))

    def _validate_and_accept(self):
        payload = self.get_payload()
        if not payload["client_id"] and not payload["client_name"]:
            QMessageBox.warning(self, "Client requis", "Choisissez un client ou saisissez un nouveau nom.")
            return
        if payload["amount_da"] <= 0 and payload["weight_g"] <= 0:
            QMessageBox.warning(self, "Crédit requis", "Saisissez un montant ou un poids.")
            return
        if payload["paid_amount_da"] > payload["amount_da"] and payload["amount_da"] > 0:
            QMessageBox.warning(self, "Montant invalide", "Le montant versé ne peut pas dépasser le montant du crédit.")
            return
        self.accept()

    def get_payload(self):
        selected_client = self.combo_client.currentData() or {}
        client_name = self.inp_client_name.text().strip() or selected_client.get("name") or ""
        return {
            "client_id": selected_client.get("id"),
            "client_name": client_name,
            "credit_date": self.date_credit.date().toPython(),
            "object_description": self.inp_object.text().strip(),
            "weight_g": self.spin_weight.value(),
            "amount_da": self.spin_amount.value(),
            "paid_amount_da": self.spin_paid.value(),
            "remaining_amount_da": self.spin_remaining.value(),
            "observation": self.txt_observation.toPlainText().strip(),
        }


class ClientsTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.current_edit_id = None
        
        # --- متغيرات الـ Lazy Loading والبحث ---
        self.current_offset = 0
        self.limit = 50
        self.current_search = ""
        self.is_loading = False
        self.has_more_data = True
        self._touch_keyboard = None
        
        # مؤقت للبحث (Debounce) لتخفيف الضغط على قاعدة البيانات
        self.search_timer = QTimer()
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.perform_search)
        
        self.init_ui()

    def init_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        self.clients_page = QWidget()
        layout = QHBoxLayout(self.clients_page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # --- الجزء الأيسر: الجدول والتحكم ---
        table_container = QVBoxLayout()
        
        # أزرار التحكم العلوي
        btn_layout = QHBoxLayout()
        
        self.btn_refresh = QPushButton(" Actualiser")
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        apply_touch_button_defaults(self.btn_refresh)
        self.btn_refresh.clicked.connect(self.refresh_data)
        
        # زر التفاصيل (الذي طلبته)
        self.btn_details = QPushButton(" Détails & Versements")
        self.btn_details.setIcon(qta.icon("fa5s.folder-open", color="white"))
        apply_touch_button_defaults(self.btn_details, primary=True)
        self.btn_details.setStyleSheet("""
            QPushButton { background-color: #27ae60; color: white; font-weight: bold; padding: 6px 12px; border-radius: 5px; }
            QPushButton:hover { background-color: #2ecc71; }
            QPushButton:disabled { background-color: #95a5a6; }
        """)
        self.btn_details.setEnabled(False) 
        self.btn_details.clicked.connect(self.open_client_details)

        self.btn_credit_manage = QPushButton(" Gestion Credit Client")
        self.btn_credit_manage.setIcon(qta.icon("fa5s.hand-holding-usd", color="#8e44ad"))
        self.btn_credit_manage.setProperty("permission_key", "act_client_manage")
        self.btn_credit_manage.setProperty("permission_label", "Gerer credit client")
        apply_touch_button_defaults(self.btn_credit_manage)
        self.btn_credit_manage.clicked.connect(self.open_credit_client_management)
        
        self.btn_delete = QPushButton(" Supprimer")
        self.btn_delete.setIcon(qta.icon("fa5s.trash", color="#e74c3c"))
        apply_touch_button_defaults(self.btn_delete, danger=True)
        self.btn_delete.setStyleSheet("color: #e74c3c; font-weight: bold;")
        self.btn_delete.clicked.connect(self.delete_client)
        
        btn_layout.addWidget(self.btn_refresh)
        btn_layout.addWidget(self.btn_details)
        btn_layout.addWidget(self.btn_credit_manage)
        btn_layout.addWidget(self.btn_delete)
        btn_layout.addStretch()
        table_container.addLayout(btn_layout)

        # مربع البحث الذكي
        search_row = QHBoxLayout()
        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 Rechercher client: nom, téléphone, facture ou VRS...")
        apply_touch_input_defaults(self.inp_search)
        self.inp_search.setStyleSheet("font-size: 15px; padding: 8px; border: 1px solid #bdc3c7; border-radius: 5px;")
        self.inp_search.textChanged.connect(self.on_search_text_changed)
        search_row.addWidget(self.inp_search, 1)
        self.btn_search_keyboard = QPushButton("Clavier")
        apply_touch_button_defaults(self.btn_search_keyboard)
        self.btn_search_keyboard.clicked.connect(lambda: self.open_virtual_keyboard(self.inp_search))
        search_row.addWidget(self.btn_search_keyboard)
        table_container.addLayout(search_row)

        # إعداد الجدول مع دعم التحميل التدريجي
        self.table = QTableWidget()
        apply_touch_table_defaults(self.table)
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Nom du Client", "Téléphone"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        
        # ربط أحداث الجدول
        self.table.clicked.connect(self.on_table_click)
        self.table.cellDoubleClicked.connect(self.open_client_details) # فتح بالتفاصيل بالنقر المزدوج
        self.table.itemSelectionChanged.connect(self.on_selection_changed)
        self.table.verticalScrollBar().valueChanged.connect(self.on_scroll)
        
        table_container.addWidget(self.table)
        layout.addLayout(table_container, stretch=1)

        # --- الجزء الأيمن: نموذج الإضافة والتعديل ---
        form_wrapper = QGroupBox("Informations du Client")
        form_wrapper.setFixedWidth(350)
        form_layout = QVBoxLayout(form_wrapper)
        
        self.form = QFormLayout()
        self.inp_name = QLineEdit()
        self.inp_phone = QLineEdit()
        self.inp_address = QTextEdit()
        apply_touch_input_defaults(self.inp_name)
        apply_touch_input_defaults(self.inp_phone)
        apply_touch_input_defaults(self.inp_address)
        self.inp_address.setMaximumHeight(60)
        self.inp_notes = QTextEdit()
        apply_touch_input_defaults(self.inp_notes)
        self.inp_notes.setMaximumHeight(60)
        
        self.form.addRow("Nom:", self.inp_name)
        self.form.addRow("Tél:", self.inp_phone)
        self.form.addRow("Adresse:", self.inp_address)
        self.form.addRow("Notes:", self.inp_notes)
        form_layout.addLayout(self.form)
        
        actions_box = QHBoxLayout()
        self.btn_form_keyboard = QPushButton("Clavier")
        apply_touch_button_defaults(self.btn_form_keyboard)
        self.btn_form_keyboard.clicked.connect(lambda: self.open_virtual_keyboard(self.inp_name))
        actions_box.addWidget(self.btn_form_keyboard)

        self.btn_save = QPushButton(" Enregistrer")
        self.btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        apply_touch_button_defaults(self.btn_save, primary=True)
        self.btn_save.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold; padding: 8px;")
        self.btn_save.clicked.connect(self.save_client)
        
        self.btn_clear = QPushButton(" Nouveau")
        apply_touch_button_defaults(self.btn_clear)
        self.btn_clear.clicked.connect(self.clear_form)
        
        actions_box.addWidget(self.btn_save)
        actions_box.addWidget(self.btn_clear)
        form_layout.addLayout(actions_box)
        form_layout.addStretch()

        layout.addWidget(form_wrapper)
        self.tabs.addTab(self.clients_page, qta.icon("fa5s.users"), "Clients")
        self.credit_page = self._create_credit_client_tab()
        self.tabs.addTab(self.credit_page, qta.icon("fa5s.hand-holding-usd"), "Crédit client")
        self.tabs.currentChanged.connect(self._on_main_tab_changed)
        
        # تحميل البيانات لأول مرة
        defer_initial_load(self, self.refresh_data)

    def _create_credit_client_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        actions = QHBoxLayout()
        self.btn_credit_new = QPushButton("Nouveau crédit")
        self.btn_credit_edit = QPushButton("Modifier")
        self.btn_credit_ready = QPushButton("Marquer prêt")
        self.btn_credit_publish = QPushButton("Publier")
        self.btn_credit_view_client = QPushButton("Voir client")
        self.btn_credit_view_payments = QPushButton("Voir versements")
        self.btn_credit_refresh = QPushButton("Actualiser")
        for button, icon_name, color in (
            (self.btn_credit_new, "fa5s.plus", "#27ae60"),
            (self.btn_credit_edit, "fa5s.edit", "#546e7a"),
            (self.btn_credit_ready, "fa5s.check", "#2980b9"),
            (self.btn_credit_publish, "fa5s.upload", "#8e44ad"),
            (self.btn_credit_view_client, "fa5s.user", "#16a085"),
            (self.btn_credit_view_payments, "fa5s.list-ul", "#0f8f83"),
            (self.btn_credit_refresh, "fa5s.sync-alt", "#2c3e50"),
        ):
            try:
                button.setIcon(qta.icon(icon_name, color=color))
            except Exception:
                pass
            apply_touch_button_defaults(
                button,
                primary=button in (self.btn_credit_new, self.btn_credit_publish),
            )
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)

        self.lbl_credit_empty = QLabel("Aucun crédit client. Utilisez Nouveau crédit pour commencer.")
        self.lbl_credit_empty.setStyleSheet(
            "background-color:#f8fbff;border:1px solid #d6e4f0;border-radius:6px;"
            "padding:10px;color:#34495e;font-weight:bold;"
        )
        layout.addWidget(self.lbl_credit_empty)

        self.tbl_client_credit = QTableWidget(0, 10)
        self.tbl_client_credit.setHorizontalHeaderLabels([
            "Client", "Date", "Objet", "Poids", "Montant", "Verse",
            "Reste", "État", "Facture", "Observation"
        ])
        self.tbl_client_credit.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_client_credit.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl_client_credit.setAlternatingRowColors(True)
        self.tbl_client_credit.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tbl_client_credit.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl_client_credit.horizontalHeader().setSectionResizeMode(9, QHeaderView.Stretch)
        apply_touch_table_defaults(self.tbl_client_credit)
        self.tbl_client_credit.itemSelectionChanged.connect(self._on_credit_selection_changed)
        self.tbl_client_credit.cellDoubleClicked.connect(lambda *_args: self.edit_selected_credit())
        layout.addWidget(self.tbl_client_credit, 1)

        self.btn_credit_new.clicked.connect(self.new_client_credit)
        self.btn_credit_edit.clicked.connect(self.edit_selected_credit)
        self.btn_credit_ready.clicked.connect(self.mark_selected_credit_ready)
        self.btn_credit_publish.clicked.connect(self.publish_selected_credit)
        self.btn_credit_view_client.clicked.connect(self.view_selected_credit_client)
        self.btn_credit_view_payments.clicked.connect(self.view_selected_credit_payments)
        self.btn_credit_refresh.clicked.connect(self.load_credit_client_data)
        self._on_credit_selection_changed()
        return page

    def _on_main_tab_changed(self, index):
        if getattr(self, "credit_page", None) is not None and self.tabs.widget(index) is self.credit_page:
            self.load_credit_client_data()

    def open_virtual_keyboard(self, target=None):
        if target is not None:
            target.setFocus()
        if self._touch_keyboard is None:
            from ui.tools.virtual_keyboard import VirtualKeyboardDialog
            self._touch_keyboard = VirtualKeyboardDialog(self)
        self._touch_keyboard.show()
        self._touch_keyboard.raise_()

    def close_virtual_keyboard(self):
        if self._touch_keyboard and self._touch_keyboard.isVisible():
            self._touch_keyboard.close()

    # ==========================================
    # منطق Lazy Loading والبحث
    # ==========================================
    
    def on_search_text_changed(self, text):
        self.current_search = text.strip()
        self.search_timer.start(400) # تأخير البحث قليلاً

    def perform_search(self):
        self.refresh_data()

    def on_scroll(self, value):
        if self.is_loading or not self.has_more_data:
            return
        
        scrollbar = self.table.verticalScrollBar()
        # إذا قارب المستخدم على الوصول لنهاية السكرول
        if value >= scrollbar.maximum() - 10:
            self.current_offset += self.limit
            self.load_data(append=True)

    def load_data(self, append=False):
        if self.is_loading: return
        self.is_loading = True
        
        if not append:
            self.table.setRowCount(0)
            self.current_offset = 0
            self.has_more_data = True
            
        # جلب البيانات باستخدام Pagination من المانجر
        clients = self.manager.clients.get_clients_paginated(
            search_text=self.current_search, 
            limit=self.limit, 
            offset=self.current_offset
        )
        
        if len(clients) < self.limit:
            self.has_more_data = False
            
        for client in clients:
            row = self.table.rowCount()
            self.table.insertRow(row)
            
            self.table.setItem(row, 0, QTableWidgetItem(str(client['id'])))
            
            name_item = QTableWidgetItem(client['name'])
            name_item.setData(Qt.UserRole, client) # تخزين البيانات الكاملة في الخلية
            self.table.setItem(row, 1, name_item)
            
            self.table.setItem(row, 2, QTableWidgetItem(client.get('phone') or ''))
            
        self.is_loading = False

    def refresh_data(self):
        self.load_data(append=False)
        if getattr(self, "tabs", None) is not None and self.tabs.currentWidget() is getattr(self, "credit_page", None):
            self.load_credit_client_data()

    def _credit_service(self):
        service = getattr(self.manager, "client_credits", None)
        if service is None:
            QMessageBox.warning(self, "Crédit client", "Le service Crédit client n'est pas disponible.")
        return service

    @staticmethod
    def _credit_status_label(status):
        return {
            "NEEDS_REVIEW": "Brouillon",
            "READY": "À vérifier",
            "PUBLISHED": "Publié",
            "INVALID": "À vérifier",
            "OUT_OF_SCOPE": "À vérifier",
        }.get(str(status or ""), str(status or "Brouillon"))

    def load_credit_client_data(self):
        service = getattr(self.manager, "client_credits", None)
        self.tbl_client_credit.setRowCount(0)
        if service is None:
            self.lbl_credit_empty.setText("Le service Crédit client n'est pas disponible.")
            self.lbl_credit_empty.setVisible(True)
            return
        try:
            rows = service.list_staged_credit_rows(limit=1000)
        except Exception as exc:
            QMessageBox.critical(self, "Crédit client", f"Impossible de charger les crédits: {exc}")
            rows = []
        self.lbl_credit_empty.setVisible(not bool(rows))
        if not rows:
            self._on_credit_selection_changed()
            return
        for credit in rows:
            row = self.tbl_client_credit.rowCount()
            self.tbl_client_credit.insertRow(row)
            values = [
                credit.get("client_name") or "",
                str(credit.get("credit_date") or "")[:10],
                credit.get("object_description") or "",
                f"{float(credit.get('weight_g') or 0):,.3f}",
                f"{float(credit.get('amount_da') or 0):,.2f}",
                f"{float(credit.get('paid_amount_da') or 0):,.2f}",
                f"{float(credit.get('remaining_amount_da') or 0):,.2f}",
                self._credit_status_label(credit.get("validation_status")),
                str(credit.get("published_sale_id") or ""),
                credit.get("observation") or "",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, credit)
                if credit.get("validation_status") == "PUBLISHED":
                    item.setForeground(QColor("#27ae60"))
                elif credit.get("validation_status") == "READY":
                    item.setForeground(QColor("#8e44ad"))
                self.tbl_client_credit.setItem(row, column, item)
        self._on_credit_selection_changed()

    def _selected_credit_row(self):
        current_row = self.tbl_client_credit.currentRow()
        if current_row < 0 and self.tbl_client_credit.selectedItems():
            current_row = self.tbl_client_credit.selectedItems()[0].row()
        if current_row < 0:
            return None
        item = self.tbl_client_credit.item(current_row, 0)
        return item.data(Qt.UserRole) if item else None

    def _on_credit_selection_changed(self):
        credit = self._selected_credit_row() if hasattr(self, "tbl_client_credit") else None
        has_credit = bool(credit)
        is_published = bool(credit and credit.get("published_sale_id"))
        for button in (
            getattr(self, "btn_credit_edit", None),
            getattr(self, "btn_credit_ready", None),
            getattr(self, "btn_credit_publish", None),
            getattr(self, "btn_credit_view_client", None),
            getattr(self, "btn_credit_view_payments", None),
        ):
            if button is not None:
                button.setEnabled(has_credit)
        if has_credit:
            self.btn_credit_edit.setEnabled(not is_published)
            self.btn_credit_ready.setEnabled(not is_published)
            self.btn_credit_publish.setEnabled(not is_published)
            self.btn_credit_view_payments.setEnabled(is_published)

    def _selected_client_from_table(self):
        row = self.table.currentRow()
        if row >= 0 and self.table.item(row, 1):
            return self.table.item(row, 1).data(Qt.UserRole)
        return None

    def _save_credit_payload(self, payload, row_id=None, status="NEEDS_REVIEW"):
        service = self._credit_service()
        if service is None:
            return
        if row_id:
            service.update_staged_credit_row(
                row_id,
                client_id=payload.get("client_id"),
                client_name=payload.get("client_name", ""),
                credit_date=payload.get("credit_date"),
                object_description=payload.get("object_description", ""),
                weight_g=payload.get("weight_g"),
                amount_da=payload.get("amount_da"),
                paid_amount_da=payload.get("paid_amount_da"),
                remaining_amount_da=payload.get("remaining_amount_da"),
                observation=payload.get("observation", ""),
                validation_status=status,
                validation_message="Crédit client mis à jour depuis le programme.",
            )
        else:
            batch_id = service.get_or_create_manual_batch()
            payload = dict(payload)
            payload["validation_status"] = status
            payload["validation_message"] = "Crédit client créé depuis le programme."
            service.stage_credit_rows(batch_id, [payload])
        self.load_credit_client_data()

    def new_client_credit(self):
        dialog = ClientCreditEditorDialog(
            self.manager,
            self,
            selected_client=self._selected_client_from_table(),
        )
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            self._save_credit_payload(dialog.get_payload(), status="NEEDS_REVIEW")
        except Exception as exc:
            QMessageBox.critical(self, "Crédit client", str(exc))

    def edit_selected_credit(self):
        credit = self._selected_credit_row()
        if not credit:
            return
        if credit.get("published_sale_id") or credit.get("validation_status") == "PUBLISHED":
            QMessageBox.information(self, "Crédit client", "Un crédit publié ne peut pas être modifié directement.")
            return
        dialog = ClientCreditEditorDialog(self.manager, self, credit=credit)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            self._save_credit_payload(dialog.get_payload(), row_id=credit["id"], status=credit.get("validation_status") or "NEEDS_REVIEW")
        except Exception as exc:
            QMessageBox.critical(self, "Crédit client", str(exc))

    def mark_selected_credit_ready(self):
        credit = self._selected_credit_row()
        if not credit:
            return
        if credit.get("published_sale_id"):
            QMessageBox.information(self, "Crédit client", "Ce crédit est déjà publié.")
            return
        payload = {
            "client_id": credit.get("client_id"),
            "client_name": credit.get("client_name"),
            "credit_date": credit.get("credit_date"),
            "object_description": credit.get("object_description"),
            "weight_g": credit.get("weight_g"),
            "amount_da": credit.get("amount_da"),
            "paid_amount_da": credit.get("paid_amount_da"),
            "remaining_amount_da": credit.get("remaining_amount_da"),
            "observation": credit.get("observation"),
        }
        try:
            self._save_credit_payload(payload, row_id=credit["id"], status="READY")
        except Exception as exc:
            QMessageBox.critical(self, "Crédit client", str(exc))

    def publish_selected_credit(self):
        credit = self._selected_credit_row()
        if not credit:
            return
        if credit.get("published_sale_id"):
            QMessageBox.information(self, "Crédit client", "Ce crédit est déjà publié.")
            return
        if credit.get("validation_status") != "READY":
            QMessageBox.warning(self, "Crédit client", "Marquez ce crédit prêt avant publication.")
            return
        reply = QMessageBox.question(
            self,
            "Publier crédit client",
            "Publier ce crédit client dans les dettes et versements ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        service = self._credit_service()
        if service is None:
            return
        try:
            service.publish_staged_credit_row(credit["id"])
        except Exception as exc:
            QMessageBox.critical(self, "Crédit client", str(exc))
            return
        self.load_credit_client_data()
        QMessageBox.information(self, "Crédit client", "Crédit client publié.")

    def view_selected_credit_client(self):
        credit = self._selected_credit_row()
        client_id = credit.get("client_id") if credit else None
        if not client_id:
            QMessageBox.information(self, "Crédit client", "Ce crédit n'est pas encore lié à un client existant.")
            return
        self.open_client_details_by_id(client_id)

    def view_selected_credit_payments(self):
        credit = self._selected_credit_row()
        sale_id = credit.get("published_sale_id") if credit else None
        if not sale_id:
            QMessageBox.information(self, "Crédit client", "Publiez ce crédit avant d'ouvrir ses versements.")
            return
        from ui.widgets.sales.sales.payment_history_dialog import PaymentHistoryDialog
        PaymentHistoryDialog(int(sale_id), self.manager, parent=self).exec()

    # ==========================================
    # منطق فتح التفاصيل والعمليات
    # ==========================================

    def on_selection_changed(self):
        self.btn_details.setEnabled(len(self.table.selectedItems()) > 0)

    def open_client_details(self):
        row = self.table.currentRow()
        if row < 0: return
        
        # الحصول على ID العميل من البيانات المخزنة في الصف
        client_data = self.table.item(row, 1).data(Qt.UserRole)
        client_id = client_data['id']
        self.open_client_details_by_id(client_id)

    def open_client_details_by_id(self, client_id):
        try:
            # جلب نسخة "طازجة" من بيانات العميل من قاعدة البيانات
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT * FROM Clients WHERE id = %s", (client_id,))
                fresh_data = cursor.fetchone()
                
            if fresh_data:
                from ui.dialogs.customer_detail_dialog import CustomerDetailDialog

                dlg = CustomerDetailDialog(fresh_data, self.manager, parent=self)
                dlg.showMaximized()
                dlg.exec()
                # تحديث الجدول بعد الإغلاق لاحتمال وجود تعديلات
                self.refresh_data() 
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'ouvrir les détails: {e}")

    def open_credit_client_management(self):
        self.tabs.setCurrentWidget(self.credit_page)
        self.load_credit_client_data()

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 1).data(Qt.UserRole)
        if data:
            self.current_edit_id = data['id']
            self.inp_name.setText(data['name'])
            self.inp_phone.setText(data.get('phone') or '')
            self.inp_address.setPlainText(data.get('address') or '')
            self.inp_notes.setPlainText(data.get('notes') or '')
            self.btn_save.setText(" Modifier")

    def save_client(self):
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Erreur", "Le nom est obligatoire.")
            return
            
        try:
            if self.current_edit_id:
                self.manager.clients.update_client(
                    self.current_edit_id, name, self.inp_phone.text(), 
                    self.inp_address.toPlainText(), self.inp_notes.toPlainText()
                )
            else:
                self.manager.clients.add_client(
                    name, self.inp_phone.text(), 
                    self.inp_address.toPlainText(), self.inp_notes.toPlainText()
                )
            self.refresh_data()
            self.clear_form()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def delete_client(self):
        if not self.current_edit_id: return
        if QMessageBox.question(self, "Confirm", "Supprimer ce client ?") == QMessageBox.Yes:
            if self.manager.clients.delete_client(self.current_edit_id):
                self.refresh_data()
                self.clear_form()
            else:
                QMessageBox.warning(self, "Erreur", "Action impossible (Dettes ou historique existant).")

    def clear_form(self):
        self.current_edit_id = None
        self.inp_name.clear()
        self.inp_phone.clear()
        self.inp_address.clear()
        self.inp_notes.clear()
        self.btn_save.setText(" Enregistrer")
        self.table.clearSelection()
