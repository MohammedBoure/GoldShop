# ui/widgets/partners/clients_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QTextEdit, QLabel, QCheckBox, QDialog, QDoubleSpinBox, 
    QDialogButtonBox, QComboBox, QSizePolicy
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

# =============================================================================
# Main Clients Tab
# =============================================================================
from PySide6.QtCore import QTimer # تأكد من إضافة QTimer إذا لم تكن مستوردة في الأعلى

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
        
        # مؤقت للبحث (Debounce) لتخفيف الضغط على قاعدة البيانات
        self.search_timer = QTimer()
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.perform_search)
        
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        table_layout = QVBoxLayout()
        
        # --- 1. أزرار التحكم ومربع البحث ---
        btn_layout = QHBoxLayout()
        self.btn_refresh = QPushButton(" Actualiser")
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.clicked.connect(self.refresh_data)
        
        self.btn_delete = QPushButton(" Supprimer le client")
        self.btn_delete.setIcon(qta.icon("fa5s.trash", color="#e74c3c"))
        self.btn_delete.setStyleSheet("color: #e74c3c; font-weight: bold;")
        self.btn_delete.clicked.connect(self.delete_client)
        
        btn_layout.addWidget(self.btn_refresh)
        btn_layout.addWidget(self.btn_delete)
        btn_layout.addStretch()
        table_layout.addLayout(btn_layout)

        # مربع البحث
        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 Rechercher un client par nom ou téléphone...")
        self.inp_search.setStyleSheet("font-size: 16px; padding: 10px; border: 2px solid #bdc3c7; border-radius: 6px;")
        self.inp_search.textChanged.connect(self.on_search_text_changed)
        table_layout.addWidget(self.inp_search)

        # --- 2. إعداد الجدول ---
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Nom du Client", "Téléphone"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.clicked.connect(self.on_table_click)
        
        # ربط شريط التمرير بالتحميل التدريجي
        self.table.verticalScrollBar().valueChanged.connect(self.on_scroll)
        
        table_layout.addWidget(self.table)

        # --- 3. قسم تفاصيل الزبون ---
        form_wrapper = QGroupBox("Détails du Client")
        form_wrapper.setFixedWidth(380)
        form_layout = QVBoxLayout(form_wrapper)
        
        form = QFormLayout()
        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("Nom complet du client")
        self.inp_phone = QLineEdit()
        self.inp_phone.setPlaceholderText("0555...")
        self.inp_address = QTextEdit()
        self.inp_address.setMaximumHeight(50)
        self.inp_notes = QTextEdit()
        self.inp_notes.setMaximumHeight(50)
        
        form.addRow("Nom Complet:", self.inp_name)
        form.addRow("Téléphone:", self.inp_phone)
        form.addRow("Adresse:", self.inp_address)
        form.addRow("Notes:", self.inp_notes)
        form_layout.addLayout(form)
        
        actions_box = QHBoxLayout()
        self.btn_save = QPushButton(" Enregistrer")
        self.btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        self.btn_save.setStyleSheet("background-color: #2980b9; color: white; padding: 8px; font-weight: bold; border-radius: 5px;")
        self.btn_save.clicked.connect(self.save_client)
        
        self.btn_clear = QPushButton(" Nouveau")
        self.btn_clear.setIcon(qta.icon("fa5s.plus", color="#2c3e50"))
        self.btn_clear.setStyleSheet("padding: 8px; font-weight: bold; border-radius: 5px;")
        self.btn_clear.clicked.connect(self.clear_form)
        
        actions_box.addWidget(self.btn_save)
        actions_box.addWidget(self.btn_clear)
        form_layout.addLayout(actions_box)
        form_layout.addStretch()

        layout.addLayout(table_layout)
        layout.addWidget(form_wrapper)
        
        self.load_data()

    # ==========================================
    # أحداث البحث والتحميل التدريجي
    # ==========================================
    
    def on_search_text_changed(self, text):
        self.current_search = text.strip()
        # ننتظر 400 ملي ثانية قبل البحث (لتجنب البحث مع كل حرف)
        self.search_timer.start(400)

    def perform_search(self):
        self.current_offset = 0
        self.has_more_data = True
        self.load_data(append=False)

    def on_scroll(self, value):
        if self.is_loading or not self.has_more_data:
            return
        
        scrollbar = self.table.verticalScrollBar()
        # إذا وصل المستخدم إلى قبل النهاية بقليل، قم بتحميل المزيد
        if value >= scrollbar.maximum() - 5:
            self.current_offset += self.limit
            self.load_data(append=True)

    def load_data(self, append=False):
        if self.is_loading:
            return
            
        self.is_loading = True
        
        if not append:
            self.table.setRowCount(0)
            
        # جلب البيانات من مدير قاعدة البيانات
        clients = self.manager.clients.get_clients_paginated(
            search_text=self.current_search, 
            limit=self.limit, 
            offset=self.current_offset
        )
        
        # التحقق مما إذا كان هناك المزيد من البيانات للتحميل في المستقبل
        if len(clients) < self.limit:
            self.has_more_data = False
            
        # إضافة الزبائن للجدول
        for client in clients:
            row = self.table.rowCount()
            self.table.insertRow(row)
            
            self.table.setItem(row, 0, QTableWidgetItem(str(client['id'])))
            
            item_name = QTableWidgetItem(client['name'])
            item_name.setData(Qt.UserRole, client)
            self.table.setItem(row, 1, item_name)
            
            self.table.setItem(row, 2, QTableWidgetItem(client.get('phone', '')))
            
        self.is_loading = False

    def refresh_data(self):
        self.current_offset = 0
        self.has_more_data = True
        self.inp_search.clear() # تفريغ البحث عند التحديث
        self.load_data(append=False)

    # ==========================================
    # إدارة العمليات على الزبائن
    # ==========================================

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        
        item = self.table.item(row, 1)
        data = item.data(Qt.UserRole)
        
        if data:
            self.current_edit_id = data['id']
            self.inp_name.setText(data.get('name', ''))
            self.inp_phone.setText(data.get('phone', '') or '')
            self.inp_address.setPlainText(data.get('address', '') or '')
            self.inp_notes.setPlainText(data.get('notes', '') or '')
            self.btn_save.setText(" Modifier le Client")

    def save_client(self):
        name = self.inp_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Attention", "Le nom du client est obligatoire.")
            return
        
        if self.current_edit_id:
            self.manager.clients.update_client(self.current_edit_id, name, 
                                             self.inp_phone.text(), 
                                             self.inp_address.toPlainText(), 
                                             self.inp_notes.toPlainText())
            QMessageBox.information(self, "Succès", "Client modifié avec succès.")
        else:
            self.manager.clients.add_client(name, self.inp_phone.text(), 
                                          self.inp_address.toPlainText(), 
                                          self.inp_notes.toPlainText())
            QMessageBox.information(self, "Succès", "Nouveau client ajouté.")
            
        self.refresh_data()
        self.clear_form()

    def delete_client(self):
        if not self.current_edit_id: return
        confirm = QMessageBox.question(self, "Confirmation", 
                                       "Êtes-vous sûr de vouloir supprimer ce client ?\n(Impossible s'il a des dettes ou un historique)", 
                                       QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            if self.manager.clients.delete_client(self.current_edit_id):
                self.refresh_data()
                self.clear_form()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible de supprimer. Ce client possède un historique de transactions ou des dettes en cours.")

    def clear_form(self):
        self.current_edit_id = None
        self.inp_name.clear()
        self.inp_phone.clear()
        self.inp_address.clear()
        self.inp_notes.clear()
        self.btn_save.setText(" Enregistrer")
        self.table.clearSelection()