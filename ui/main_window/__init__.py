# ui/main_window.py

import os
import sys
import logging

import qtawesome as qta
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QWidget,
)

from database import active_user_id
from ui.auto_permissions import AutoPermissionController
from ui.account_switcher_dialog import AccountSwitcherDialog
from ui.dialog_theme import apply_dialog_theme
from ui.main_window.appearance import MainWindowAppearanceMixin, get_resource_path
from ui.main_window.background import MainWindowBackgroundMixin
from ui.main_window.pages import MainWindowPagesMixin
from ui.main_window.permissions import MainWindowPermissionsMixin


class ToolsDialog(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("Outils & Calculs")
        self.setFixedSize(600, 350)
        self.setStyleSheet("QDialog { background-color: #ecf0f1; }")
        self.init_ui()

    def init_ui(self):
        layout = QGridLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        button_style = """
            QPushButton {
                background-color: white; border: 2px solid #bdc3c7; border-radius: 10px;
                font-size: 16px; font-weight: bold; color: #2c3e50; padding: 15px; text-align: left;
            }
            QPushButton:hover { background-color: #3498db; color: white; border: 2px solid #2980b9; }
        """

        tools = [
            ("Calculatrice Or", "fa5s.calculator", "tool_calculator", self.main_window.open_calculator),
            ("Contrôle Caisse", "fa5s.clipboard-list", "tool_audit", self.main_window.open_global_audit),
            ("Calculateur Zakat", "fa5s.hand-holding-heart", "tool_zakat", self.main_window.open_zakat),
            ("Marché (Devises)", "fa5s.globe-africa", "tool_market_prices", self.main_window.open_market_tool),
            ("Clavier Virtuel", "fa5s.keyboard", "tool_calculator", self.main_window.open_keyboard),
            ("Pavé Numérique", "fa5s.th", "tool_calculator", self.main_window.open_numpad),
        ]

        row, column = 0, 0
        for title, icon, permission_key, action in tools:
            if self.main_window.has_permission(permission_key):
                button = QPushButton(f"  {title}")
                button.setIcon(qta.icon(icon, color="#34495e"))
                button.setIconSize(QSize(30, 30))
                button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
                button.setStyleSheet(button_style)
                button.clicked.connect(self.wrap_action(action))
                layout.addWidget(button, row, column)
                column += 1
                if column > 1:
                    column = 0
                    row += 1

        close_button = QPushButton(" Fermer")
        close_button.setIcon(qta.icon("fa5s.times", color="white"))
        close_button.setStyleSheet(
            "background-color: #e74c3c; color: white; font-weight: bold; "
            "font-size: 16px; border-radius: 10px; padding: 10px;"
        )
        close_button.clicked.connect(self.reject)
        layout.addWidget(close_button, row + 1, 0, 1, 2)

    def wrap_action(self, action):
        def wrapper():
            self.accept()
            action()

        return wrapper


class MainWindow(
    MainWindowBackgroundMixin,
    MainWindowPermissionsMixin,
    MainWindowAppearanceMixin,
    MainWindowPagesMixin,
    QMainWindow,
):
    def __init__(self, data_manager, current_user):
        super().__init__()
        self.data_manager = data_manager
        self.current_user = current_user

        active_user_id.set(self.current_user["id"])

        self.user_permissions = self._parse_permissions()
        self.user_permissions_set = set(self.user_permissions)
        self._permission_source_token = self._current_permission_source_token()
        self._permission_signature_cache = None
        self._skip_exit_confirmation = False
        self.auto_permissions = AutoPermissionController(
            self.has_permission,
            is_admin=self._is_admin_user,
            permission_signature_provider=self._permission_signature,
            parent=self,
        )

        self.config_file = "config.json"
        self._ui_customization_cache = None
        self._ui_customization_cache_mtime = None
        self.auto_permissions.set_ui_customization_provider(self.get_ui_customization_config)

        self.zoom_scale = 1.0
        self.load_saved_zoom()
        self.base_sidebar_full = 250
        self.base_sidebar_compact = 70
        self.loaded_pages = {}
        self.is_sidebar_expanded = True
        self.sidebar_full_width = int(self.base_sidebar_full * self.zoom_scale)
        self.sidebar_compact_width = int(self.base_sidebar_compact * self.zoom_scale)
        self.button_texts = {}

        role_display = current_user.get("role", "User")
        self.setWindowTitle(f"GoldShop Manager - {current_user['username']} ({role_display})")
        self.setMinimumSize(QSize(1024, 700))
        self.setWindowState(Qt.WindowMaximized)

        self.main_widget = QWidget()
        self.main_widget.setObjectName("main_widget")
        self.setCentralWidget(self.main_widget)
        self.main_layout = QHBoxLayout(self.main_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        self._setup_sidebar()

        self.content_area = QStackedWidget()
        self.main_layout.addWidget(self.content_area)

        self._init_placeholders()
        self.refresh_ui_scaling()
        if self._automatic_auto_permissions_enabled():
            self.auto_permissions.install_global(QApplication.instance(), self)

        QTimer.singleShot(120, self._open_first_available_page)
        QTimer.singleShot(3000, self._start_auto_backup)
        self.setup_runtime_command_watcher()
        QTimer.singleShot(4500, self.setup_duckdns_timer)
        app = QApplication.instance()
        if app is not None:
            app.current_main_window = self
            app.aboutToQuit.connect(self._stop_background_workers)

    def closeEvent(self, event):
        """يتم استدعاؤها تلقائياً عند إغلاق نافذة البرنامج"""
        if not self._skip_exit_confirmation and not self._confirm_application_exit():
            event.ignore()
            return

        self._stop_background_workers()
        event.accept()

    def _confirm_application_exit(self):
        dialog = QMessageBox(self)
        apply_dialog_theme(dialog, self, "exitConfirmationDialog")
        dialog.setIcon(QMessageBox.Question)
        dialog.setWindowTitle("Confirmation de sortie")
        dialog.setText("Voulez-vous vraiment quitter le programme ?")
        dialog.setInformativeText("Verifiez que les operations en cours sont terminees avant de fermer.")
        dialog.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        dialog.setDefaultButton(QMessageBox.No)

        yes_button = dialog.button(QMessageBox.Yes)
        no_button = dialog.button(QMessageBox.No)
        if yes_button is not None:
            yes_button.setText("Quitter")
            yes_button.setProperty("danger", True)
        if no_button is not None:
            no_button.setText("Annuler")
            no_button.setProperty("primary", True)

        return dialog.exec() == QMessageBox.Yes

    def open_numpad(self):
        if not hasattr(self, "numpad_dialog") or self.numpad_dialog is None:
            from ui.tools.virtual_numpad import VirtualNumpad

            self.numpad_dialog = VirtualNumpad("Pavé Numérique", allow_decimal=True, parent=self)

        self.numpad_dialog.clear_display()
        self.numpad_dialog.show()
        self.numpad_dialog.raise_()
        self.numpad_dialog.activateWindow()

    def open_keyboard(self):
        if not hasattr(self, "keyboard_dialog") or self.keyboard_dialog is None:
            from ui.tools.virtual_keyboard import VirtualKeyboardDialog

            self.keyboard_dialog = VirtualKeyboardDialog(parent=self)

        self.keyboard_dialog.display.clear()
        self.keyboard_dialog.show()
        self.keyboard_dialog.raise_()
        self.keyboard_dialog.activateWindow()

    def open_tools_dialog(self):
        dialog = ToolsDialog(self, self)
        self._bind_scoped_dialog(dialog, "footer_tools", "Outils")
        dialog.exec()

    def open_global_audit(self):
        if not hasattr(self, "audit_dialog") or self.audit_dialog is None:
            from ui.tools.audit_tool import GlobalAuditDialog

            self.audit_dialog = GlobalAuditDialog(self.data_manager, self.current_user, self)
        self._bind_scoped_dialog(self.audit_dialog, "tool_audit", "Controle caisse")
        self.audit_dialog.show()
        self.audit_dialog.raise_()
        self.audit_dialog.activateWindow()

    def open_market_tool(self):
        self.switch_page(10)
        if self.nav_group.checkedButton():
            self.nav_group.setExclusive(False)
            self.nav_group.checkedButton().setChecked(False)
            self.nav_group.setExclusive(True)

    def switch_to_user(self, new_user):
        if not new_user:
            return

        replacement = MainWindow(self.data_manager, new_user)
        app = QApplication.instance()
        if app is not None:
            app.current_main_window = replacement

        replacement.show()
        self._skip_exit_confirmation = True
        try:
            self.close()
        finally:
            self._skip_exit_confirmation = False

    def open_account_menu(self):
        dialog = AccountSwitcherDialog(
            self.data_manager,
            self.current_user,
            self,
            can_switch=self.has_permission("act_account_switch"),
            can_logout=self.has_permission("act_account_logout"),
            can_logout_all=self.has_permission("act_account_logout"),
        )
        if dialog.exec() != QDialog.Accepted:
            return

        if dialog.action == "logout":
            self.logout_app()
            return
        if dialog.action == "logout_all":
            self.logout_all_accounts()
            return
        if dialog.action == "switch":
            self.switch_to_user(dialog.selected_user)

    def logout_app(self):
        confirm = QMessageBox.question(
            self,
            "Déconnexion",
            "Voulez-vous vraiment vous déconnecter ?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if confirm == QMessageBox.Yes:
            self._skip_exit_confirmation = True
            try:
                if self.close():
                    os.execl(sys.executable, sys.executable, *sys.argv)
            finally:
                self._skip_exit_confirmation = False

    def logout_all_accounts(self):
        dialog = QMessageBox(self)
        apply_dialog_theme(dialog, self, "logoutAllAccountsDialog")
        dialog.setIcon(QMessageBox.Warning)
        dialog.setWindowTitle("Déconnexion globale")
        dialog.setText("Déconnecter tous les comptes sur tous les appareils ?")
        dialog.setInformativeText(
            "Tous les postes connectés à cette base fermeront GoldShop et ouvriront le graphique BullionVault."
        )
        dialog.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        dialog.setDefaultButton(QMessageBox.No)

        yes_button = dialog.button(QMessageBox.Yes)
        no_button = dialog.button(QMessageBox.No)
        if yes_button is not None:
            yes_button.setText("Déconnecter tout")
            yes_button.setProperty("danger", True)
        if no_button is not None:
            no_button.setText("Annuler")
            no_button.setProperty("primary", True)

        if dialog.exec() != QMessageBox.Yes:
            return

        try:
            from services.runtime_control import create_force_logout_command, execute_force_logout_command

            command = create_force_logout_command(
                self.data_manager.db,
                issued_by=f"ui:{self.current_user.get('username', 'unknown')}",
            )
            execute_force_logout_command(command, exit_delay_seconds=0.5)
        except Exception as exc:
            logging.exception("Global account logout failed: %s", exc)
            QMessageBox.critical(
                self,
                "Déconnexion globale",
                f"Impossible de lancer la déconnexion globale:\n{exc}",
            )

    def open_zakat(self):
        if not hasattr(self, "zakat_dialog") or self.zakat_dialog is None:
            from ui.tools.zakat_calculator import ZakatCalculatorDialog

            self.zakat_dialog = ZakatCalculatorDialog(self.data_manager, self)
        self._bind_scoped_dialog(self.zakat_dialog, "tool_zakat", "Calculateur zakat")
        self.zakat_dialog.show()
        self.zakat_dialog.raise_()
        self.zakat_dialog.activateWindow()

    def open_calculator(self):
        if not hasattr(self, "calc_dialog") or self.calc_dialog is None:
            from ui.tools.gold_calculator import GoldCalculatorDialog

            self.calc_dialog = GoldCalculatorDialog(self)
        self._bind_scoped_dialog(self.calc_dialog, "tool_calculator", "Calculatrice or")
        self.calc_dialog.show()
        self.calc_dialog.raise_()
        self.calc_dialog.activateWindow()
