# ui/widgets/settings/users_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QLabel, QCheckBox, QInputDialog
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
import qtawesome as qta

class UsersManagementView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.current_edit_id = None
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # ============================================================
        # 1. القائمة (جدول المستخدمين) - يمين
        # ============================================================
        table_layout = QVBoxLayout()
        
        # أدوات
        btn_layout = QHBoxLayout()
        self.btn_refresh = QPushButton("Actualiser")
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.clicked.connect(self.load_users)
        
        self.btn_delete = QPushButton("Supprimer")
        self.btn_delete.setIcon(qta.icon("fa5s.trash", color="#e74c3c"))
        self.btn_delete.setProperty("class", "btn_danger")
        self.btn_delete.clicked.connect(self.delete_user)

        btn_layout.addWidget(self.btn_refresh)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_delete)
        
        table_layout.addLayout(btn_layout)

        # الجدول
        self.table = QTableWidget()
        cols = ["ID", "Nom d'utilisateur", "Nom Complet", "Rôle", "Statut", "Créé le"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.clicked.connect(self.on_table_click)
        
        table_layout.addWidget(self.table)

        # ============================================================
        # 2. نموذج البيانات (يسار)
        # ============================================================
        form_box = QGroupBox("Détails de l'Utilisateur")
        form_box.setFixedWidth(350)
        form_layout = QVBoxLayout(form_box)
        
        form = QFormLayout()
        form.setVerticalSpacing(15)
        
        self.inp_username = QLineEdit()
        self.inp_username.setPlaceholderText("Identifiant unique")
        
        self.inp_fullname = QLineEdit()
        self.inp_fullname.setPlaceholderText("Nom et Prénom")
        
        self.inp_password = QLineEdit()
        self.inp_password.setEchoMode(QLineEdit.Password)
        self.inp_password.setPlaceholderText("Mot de passe")
        
        self.combo_role = QComboBox()
        self.combo_role.addItem("Vendeur (Sales)", "Sales")
        self.combo_role.addItem("Gérant (Manager)", "Manager")
        self.combo_role.addItem("Artisan", "Artisan")
        self.combo_role.addItem("Administrateur", "Admin")
        
        self.chk_active = QCheckBox("Compte Actif")
        self.chk_active.setChecked(True)

        form.addRow("Username:", self.inp_username)
        form.addRow("Nom Complet:", self.inp_fullname)
        
        # حقل كلمة المرور (نحفظه في متغير لنخفيه عند التعديل)
        self.lbl_pwd = QLabel("Mot de passe:")
        form.addRow(self.lbl_pwd, self.inp_password)
        
        form.addRow("Rôle:", self.combo_role)
        form.addRow("", self.chk_active)
        
        form_layout.addLayout(form)
        
        # أزرار التحكم
        self.btn_save = QPushButton("Créer Utilisateur")
        self.btn_save.setIcon(qta.icon("fa5s.user-plus", color="white"))
        self.btn_save.setProperty("class", "btn_primary")
        self.btn_save.clicked.connect(self.save_user)
        
        self.btn_reset_pwd = QPushButton("Réinitialiser Mot de passe")
        self.btn_reset_pwd.setIcon(qta.icon("fa5s.key", color="#2c3e50"))
        self.btn_reset_pwd.clicked.connect(self.reset_password_action)
        self.btn_reset_pwd.setVisible(False) # مخفي افتراضياً
        
        self.btn_clear = QPushButton("Nouveau")
        self.btn_clear.clicked.connect(self.clear_form)
        
        form_layout.addSpacing(20)
        form_layout.addWidget(self.btn_save)
        form_layout.addWidget(self.btn_reset_pwd)
        form_layout.addWidget(self.btn_clear)
        form_layout.addStretch()

        # التجميع
        layout.addLayout(table_layout, stretch=1)
        layout.addWidget(form_box)
        
        self.load_users()

    # ============================================================
    # المنطق (Logic)
    # ============================================================

    def load_users(self):
        self.table.setRowCount(0)
        users = self.manager.users.get_all_users()
        
        for row, user in enumerate(users):
            self.table.insertRow(row)
            
            self.table.setItem(row, 0, QTableWidgetItem(str(user['id'])))
            self.table.setItem(row, 1, QTableWidgetItem(user['username']))
            self.table.setItem(row, 2, QTableWidgetItem(user['full_name']))
            
            # تلوين الدور
            role_item = QTableWidgetItem(user['role'])
            if user['role'] == 'Admin':
                role_item.setForeground(QColor("red"))
                role_item.setFont(self.font_bold())
            self.table.setItem(row, 3, role_item)
            
            # الحالة
            status = "Actif" if user['is_active'] else "Inactif"
            status_item = QTableWidgetItem(status)
            if user['is_active']:
                status_item.setForeground(QColor("green"))
            else:
                status_item.setForeground(QColor("gray"))
            self.table.setItem(row, 4, status_item)
            
            self.table.setItem(row, 5, QTableWidgetItem(str(user['created_at'])))
            
            # تخزين البيانات
            self.table.item(row, 0).setData(Qt.UserRole, user)

    def font_bold(self):
        f = self.font()
        f.setBold(True)
        return f

    def save_user(self):
        username = self.inp_username.text().strip()
        full_name = self.inp_fullname.text().strip()
        role = self.combo_role.currentData()
        is_active = self.chk_active.isChecked()
        password = self.inp_password.text().strip()
        
        if not username or not full_name:
            QMessageBox.warning(self, "Erreur", "Le nom d'utilisateur et le nom complet sont obligatoires.")
            return

        # إضافة جديد
        if self.current_edit_id is None:
            if not password:
                QMessageBox.warning(self, "Erreur", "Le mot de passe est obligatoire pour un nouvel utilisateur.")
                return
            
            success, msg = self.manager.users.add_user(username, password, full_name, role)
            if success:
                QMessageBox.information(self, "Succès", msg)
                self.clear_form()
                self.load_users()
            else:
                QMessageBox.critical(self, "Erreur", msg)
        
        # تعديل موجود
        else:
            if self.manager.users.update_user(self.current_edit_id, full_name, role, is_active):
                QMessageBox.information(self, "Succès", "Utilisateur mis à jour.")
                self.clear_form()
                self.load_users()
            else:
                QMessageBox.critical(self, "Erreur", "Échec de la mise à jour.")

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        
        data = self.table.item(row, 0).data(Qt.UserRole)
        if data:
            self.current_edit_id = data['id']
            self.inp_username.setText(data['username'])
            self.inp_username.setDisabled(True) # لا يمكن تغيير اسم المستخدم بعد الإنشاء
            self.inp_fullname.setText(data['full_name'])
            
            idx = self.combo_role.findData(data['role'])
            if idx >= 0: self.combo_role.setCurrentIndex(idx)
            
            self.chk_active.setChecked(bool(data['is_active']))
            
            # إخفاء حقل كلمة المرور في وضع التعديل (نستخدم زر إعادة التعيين بدلاً منه)
            self.inp_password.setVisible(False)
            self.lbl_pwd.setVisible(False)
            self.btn_reset_pwd.setVisible(True)
            
            self.btn_save.setText("Mettre à jour")

    def reset_password_action(self):
        if not self.current_edit_id: return
        
        text, ok = QInputDialog.getText(self, "Réinitialiser Mot de passe", 
                                        f"Nouveau mot de passe pour {self.inp_username.text()}:", 
                                        QLineEdit.Password)
        if ok and text:
            if self.manager.users.change_password(self.current_edit_id, text):
                QMessageBox.information(self, "Succès", "Mot de passe modifié.")
            else:
                QMessageBox.critical(self, "Erreur", "Impossible de modifier le mot de passe.")

    def delete_user(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Sélection", "Veuillez sélectionner un utilisateur.")
            return
            
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        if data['username'] == 'admin':
            QMessageBox.warning(self, "Interdit", "Impossible de supprimer l'administrateur principal.")
            return

        confirm = QMessageBox.question(self, "Confirmer", 
                                       f"Supprimer l'utilisateur '{data['username']}' ?",
                                       QMessageBox.Yes | QMessageBox.No)
        
        if confirm == QMessageBox.Yes:
            if self.manager.users.delete_user(data['id']):
                self.load_users()
                self.clear_form()
                QMessageBox.information(self, "Succès", "Utilisateur supprimé.")
            else:
                QMessageBox.critical(self, "Erreur", "Erreur lors de la suppression.")

    def clear_form(self):
        self.current_edit_id = None
        self.inp_username.clear()
        self.inp_username.setDisabled(False)
        self.inp_fullname.clear()
        self.inp_password.clear()
        
        # إعادة إظهار حقل كلمة المرور
        self.inp_password.setVisible(True)
        self.lbl_pwd.setVisible(True)
        self.btn_reset_pwd.setVisible(False)
        
        self.chk_active.setChecked(True)
        self.btn_save.setText("Créer Utilisateur")