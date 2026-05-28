import logging

import qtawesome as qta
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ui.login_dialog import LoginDialog
from ui.saved_accounts import (
    get_saved_account_password,
    load_saved_accounts,
    remove_saved_account,
    save_saved_account,
)


class AccountSwitcherDialog(QDialog):
    def __init__(self, data_manager, current_user, parent=None, can_switch=True, can_logout=True):
        super().__init__(parent)
        self.data_manager = data_manager
        self.current_user = current_user or {}
        self.can_switch = bool(can_switch)
        self.can_logout = bool(can_logout)
        self.selected_user = None
        self.action = None

        self.setWindowTitle("Comptes")
        self.setFixedSize(520, 520)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._init_ui()
        self.refresh_accounts()

    def _init_ui(self):
        self.setStyleSheet(
            """
            QDialog { background-color: #ffffff; }
            QLabel#title { font-size: 22px; font-weight: 800; color: #2c3e50; }
            QLabel#subtitle { color: #607d8b; font-size: 13px; }
            QListWidget { border: 1px solid #d5dde2; border-radius: 8px; padding: 6px; }
            QPushButton { border-radius: 8px; padding: 10px 12px; font-weight: bold; }
            QPushButton#primary { background-color: #0f8f83; color: white; }
            QPushButton#secondary { background-color: #34495e; color: white; }
            QPushButton#danger { background-color: #e74c3c; color: white; }
            QPushButton#light { background-color: #ecf0f1; color: #34495e; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.setSpacing(14)

        header = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(qta.icon("fa5s.user-circle", color="#0f8f83").pixmap(44, 44))
        header.addWidget(icon)

        text_box = QVBoxLayout()
        title = QLabel("Gestion des comptes")
        title.setObjectName("title")
        current = QLabel(
            f"Compte actuel: {self.current_user.get('username', '')}"
            f" ({self.current_user.get('role', 'User')})"
        )
        current.setObjectName("subtitle")
        text_box.addWidget(title)
        text_box.addWidget(current)
        header.addLayout(text_box)
        header.addStretch()
        layout.addLayout(header)

        separator = QFrame()
        separator.setFrameShape(QFrame.HLine)
        layout.addWidget(separator)

        layout.addWidget(QLabel("Comptes enregistres pour connexion directe:"))

        self.accounts_list = QListWidget()
        self.accounts_list.itemDoubleClicked.connect(self.login_selected_account)
        layout.addWidget(self.accounts_list, 1)

        row = QHBoxLayout()
        self.btn_login = QPushButton("Entrer")
        self.btn_login.setObjectName("primary")
        self.btn_login.clicked.connect(self.login_selected_account)
        row.addWidget(self.btn_login)

        self.btn_add = QPushButton("Ajouter compte")
        self.btn_add.setObjectName("secondary")
        self.btn_add.clicked.connect(self.add_account)
        row.addWidget(self.btn_add)

        self.btn_remove = QPushButton("Retirer")
        self.btn_remove.setObjectName("light")
        self.btn_remove.clicked.connect(self.remove_selected_account)
        row.addWidget(self.btn_remove)
        layout.addLayout(row)

        bottom = QHBoxLayout()
        self.btn_logout = QPushButton("Deconnexion reelle")
        self.btn_logout.setObjectName("danger")
        self.btn_logout.clicked.connect(self.logout_requested)
        bottom.addWidget(self.btn_logout)
        bottom.addStretch()

        self.btn_cancel = QPushButton("Annuler")
        self.btn_cancel.setObjectName("light")
        self.btn_cancel.clicked.connect(self.reject)
        bottom.addWidget(self.btn_cancel)
        layout.addLayout(bottom)

    def refresh_accounts(self):
        self.accounts_list.clear()
        accounts = load_saved_accounts()
        for account in accounts:
            username = account.get("username", "")
            full_name = account.get("full_name") or username
            role = account.get("role") or "User"
            item = QListWidgetItem(f"{full_name} ({username}) - {role}")
            item.setData(Qt.UserRole, username)
            self.accounts_list.addItem(item)

        has_accounts = self.accounts_list.count() > 0
        self.btn_login.setEnabled(has_accounts and self.can_switch)
        self.btn_remove.setEnabled(has_accounts and self.can_switch)
        self.btn_add.setEnabled(self.can_switch)
        self.accounts_list.setEnabled(self.can_switch)
        self.btn_logout.setEnabled(self.can_logout)
        if has_accounts:
            self.accounts_list.setCurrentRow(0)

    def _selected_username(self):
        item = self.accounts_list.currentItem()
        return item.data(Qt.UserRole) if item is not None else ""

    def login_selected_account(self):
        username = self._selected_username()
        if not username:
            return

        password = get_saved_account_password(username)
        if not password:
            QMessageBox.warning(self, "Compte", "Impossible de lire le mot de passe sauvegarde.")
            return

        user = self.data_manager.users.authenticate(username, password)
        if not user:
            QMessageBox.warning(
                self,
                "Connexion refusee",
                "Ce compte sauvegarde n'est plus valide. Ajoutez-le de nouveau.",
            )
            return

        self.selected_user = user
        self.action = "switch"
        self.accept()

    def add_account(self):
        dialog = LoginDialog(self.data_manager)
        dialog.setWindowTitle("Ajouter un compte - GoldShop")
        if dialog.exec() != QDialog.Accepted:
            return

        user = dialog.authenticated_user
        username = dialog.inp_username.text().strip()
        password = dialog.inp_password.text()
        if not user or not username or not password:
            return

        try:
            save_saved_account(
                username,
                password,
                user.get("full_name") or "",
                user.get("role") or "",
            )
        except Exception as exc:
            logging.exception("Could not save account %s: %s", username, exc)
            QMessageBox.critical(self, "Compte", f"Impossible d'ajouter le compte:\n{exc}")
            return

        self.refresh_accounts()

    def remove_selected_account(self):
        username = self._selected_username()
        if not username:
            return
        confirm = QMessageBox.question(
            self,
            "Retirer le compte",
            f"Retirer {username} de la liste des comptes enregistres ?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if confirm == QMessageBox.Yes:
            remove_saved_account(username)
            self.refresh_accounts()

    def logout_requested(self):
        self.action = "logout"
        self.accept()
