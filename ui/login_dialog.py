# ui/login_dialog.py

import sys
import json
import os
import base64
import logging

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, 
    QMessageBox, QFrame, QHBoxLayout, QCheckBox, QApplication, QComboBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
import qtawesome as qta

from licensing import check_license
from ui.activation_dialog import ActivationDialog
from ui.saved_accounts import save_saved_account

RUNTIME_DIR = "runtime"
SESSION_FILE = os.path.join(RUNTIME_DIR, "session.json")
LEGACY_SESSION_FILE = "session.json"

def get_resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

class LoginDialog(QDialog):
    def __init__(self, data_manager):
        super().__init__()
        self.data_manager = data_manager
        self.authenticated_user = None 
        self.current_request_code = ""
        
        self.vkb = None 

        self.setWindowTitle("Connexion - GoldShop")
        self.setFixedSize(450, 650)

        try:
            icon_path = get_resource_path(os.path.join("ui", "logo.png"))
            
            if os.path.exists(icon_path):
                self.setWindowIcon(QIcon(icon_path))
            else:
                logging.warning(f"⚠️ Icône introuvable: {icon_path}")
                
        except Exception as e:
            logging.error(f"Erreur chargement icône: {e}")
        
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        
        self.init_ui()
        self.refresh_license_status()
        self.load_available_users()
        self.load_session()

    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = (screen_geom.width() - self.width()) // 2
        y = 0  # الحافة العلوية
        self.move(x, y)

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
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QLineEdit { 
                padding: 12px; border: 2px solid #ccc; border-radius: 8px; font-size: 16px; 
            }
            QLineEdit:focus { border: 2px solid #0f8f83; background-color: #f8fffd; }
            QPushButton#btn_login {
                background-color: #0f8f83; color: white; font-weight: bold;
                padding: 15px; border-radius: 8px; font-size: 18px;
            }
            QPushButton#btn_login:hover { background-color: #0a7c72; }
            QPushButton#btn_cancel {
                background-color: #ecf0f1; color: #7f8c8d; font-weight: bold; border: none; font-size: 16px; padding: 15px; border-radius: 8px;
            }
            QPushButton#btn_cancel:hover { background-color: #e74c3c; color: white; }
            QCheckBox { font-size: 15px; font-weight: bold; color: #34495e; padding: 5px; }
            QCheckBox::indicator { width: 24px; height: 24px; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 30, 40, 30)
        layout.setSpacing(15)

        # --- 1. الشعار ---
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon('fa5s.gem', color='#0f8f83').pixmap(80, 80))
        lbl_icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_icon)

        # --- 2. العنوان ---
        lbl_title = QLabel("Bienvenue")
        lbl_title.setAlignment(Qt.AlignCenter)
        lbl_title.setStyleSheet("font-size: 26px; font-weight: bold; color: #2c3e50; margin-bottom: 10px;")
        layout.addWidget(lbl_title)


        self.license_frame = QFrame()
        self.license_frame.setStyleSheet("""
            QFrame {
                background-color: #f8fffd;
                border: 1px solid #b8dfd9;
                border-radius: 8px;
            }
            QLabel {
                border: none;
                background: transparent;
                color: #2c3e50;
                font-size: 13px;
            }
            QPushButton {
                background-color: #34495e;
                color: white;
                border-radius: 6px;
                padding: 7px 10px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #2c3e50; }
        """)
        license_layout = QVBoxLayout(self.license_frame)
        license_layout.setContentsMargins(12, 9, 12, 9)
        license_layout.setSpacing(7)

        self.lbl_license_status = QLabel()
        self.lbl_license_status.setWordWrap(True)
        self.lbl_license_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        license_layout.addWidget(self.lbl_license_status)

        license_actions = QHBoxLayout()
        self.btn_copy_request_code = QPushButton("Copier le code")
        self.btn_copy_request_code.setCursor(Qt.PointingHandCursor)
        self.btn_copy_request_code.clicked.connect(self.copy_request_code)

        self.btn_activate_license = QPushButton("Activation")
        self.btn_activate_license.setCursor(Qt.PointingHandCursor)
        self.btn_activate_license.clicked.connect(self.open_activation_dialog)
        license_actions.addStretch()
        license_actions.addWidget(self.btn_copy_request_code)
        license_actions.addWidget(self.btn_activate_license)
        license_layout.addLayout(license_actions)

        layout.addWidget(self.license_frame)

        # --- 3. حقول الإدخال ---
        self.combo_known_users = QComboBox()
        self.combo_known_users.setFixedHeight(45)
        self.combo_known_users.addItem("Choisir un compte...", "")
        self.combo_known_users.currentIndexChanged.connect(self.apply_selected_user)
        layout.addWidget(self.combo_known_users)

        self.inp_username = QLineEdit()
        self.inp_username.setFixedHeight(55)
        self.inp_username.setPlaceholderText("Nom d'utilisateur")
        self.inp_username.setClearButtonEnabled(True)
        
        self.inp_password = QLineEdit()
        self.inp_password.setFixedHeight(55)
        self.inp_password.setPlaceholderText("Mot de passe")
        self.inp_password.setEchoMode(QLineEdit.Password)
        self.inp_password.setClearButtonEnabled(True)
        self.inp_password.returnPressed.connect(self.handle_login)

        layout.addWidget(self.inp_username)
        layout.addWidget(self.inp_password)

        # --- 4. خيارات إضافية (تذكرني + زر الكيبورد) ---
        options_layout = QHBoxLayout()
        
        self.chk_remember = QCheckBox("Se souvenir de moi")
        self.chk_remember.setCursor(Qt.PointingHandCursor)
        options_layout.addWidget(self.chk_remember)
        
        options_layout.addStretch() 
        
        # 🟢 زر تشغيل الكيبورد الافتراضي
        self.btn_vkb = QPushButton(" ⌨️ Clavier")
        self.btn_vkb.setCursor(Qt.PointingHandCursor)
        self.btn_vkb.setFixedHeight(45)
        self.btn_vkb.setStyleSheet("""
            QPushButton {
                background-color: #34495e; color: white; font-weight: bold; 
                padding: 5px 15px; border-radius: 8px; font-size: 14px;
            }
            QPushButton:hover { background-color: #2c3e50; }
        """)
        self.btn_vkb.clicked.connect(self.show_virtual_keyboard)
        options_layout.addWidget(self.btn_vkb)

        layout.addLayout(options_layout)

        # --- 5. الأزرار ---
        self.btn_login = QPushButton("Se connecter")
        self.btn_login.setObjectName("btn_login")
        self.btn_login.setCursor(Qt.PointingHandCursor)
        self.btn_login.clicked.connect(self.handle_login)
        
        self.btn_cancel = QPushButton("Fermer l'application")
        self.btn_cancel.setObjectName("btn_cancel")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.reject)

        layout.addWidget(self.btn_login)
        layout.addWidget(self.btn_cancel)
        
        layout.addStretch()


    def refresh_license_status(self):
        try:
            status = check_license()
        except Exception as exc:
            logging.exception("License status could not be read: %s", exc)
            self.lbl_license_status.setText(
                "Licence: erreur de lecture. Activation requise."
            )
            self.license_frame.setVisible(True)
            self.setFixedSize(450, 650)
            self.btn_copy_request_code.setEnabled(False)
            self.btn_activate_license.setEnabled(True)
            return

        self.current_request_code = status.request_code

        if status.activated:
            self.license_frame.setVisible(False)
            self.setFixedSize(450, 520)
            return
        elif status.trial_active:
            self.license_frame.setVisible(True)
            self.setFixedSize(450, 650)
            text = (
                f"Licence: essai - {status.days_remaining} jour(s) restant(s)\n"
                f"Code demande: {status.request_code}"
            )
            self.btn_activate_license.setText("Activer maintenant")
        else:
            self.license_frame.setVisible(True)
            self.setFixedSize(450, 650)
            text = (
                "Licence: essai termine - activation requise\n"
                f"Code demande: {status.request_code}"
            )
            self.btn_activate_license.setText("Activer")

        self.lbl_license_status.setText(text)
        self.btn_copy_request_code.setEnabled(bool(self.current_request_code))
        self.btn_activate_license.setEnabled(not status.activated)

    def copy_request_code(self):
        if not self.current_request_code:
            return
        QApplication.clipboard().setText(self.current_request_code)
        QMessageBox.information(
            self,
            "Code copie",
            "Le code demande a ete copie.",
        )

    def open_activation_dialog(self):
        status = check_license()
        dialog = ActivationDialog(status, self)
        if dialog.exec() == QDialog.Accepted:
            self.refresh_license_status()
            return True
        self.refresh_license_status()
        return False

    def ensure_license_allows_login(self):
        status = check_license()
        if status.can_run:
            return True
        QMessageBox.warning(
            self,
            "Activation requise",
            "La periode d'essai est terminee. Activez GoldShop pour continuer.",
        )
        return self.open_activation_dialog()

    # 🟢 دالة إظهار الكيبورد الافتراضي
    def load_available_users(self):
        try:
            users = self.data_manager.users.get_all_users()
        except Exception as exc:
            logging.exception("Could not load login users list: %s", exc)
            return

        self.combo_known_users.blockSignals(True)
        try:
            for user in users or []:
                if not user.get("is_active", True):
                    continue
                username = str(user.get("username") or "").strip()
                if not username:
                    continue
                full_name = str(user.get("full_name") or "").strip()
                role = str(user.get("role") or "").strip()
                label = username
                if full_name:
                    label = f"{full_name} ({username})"
                if role:
                    label = f"{label} - {role}"
                self.combo_known_users.addItem(label, username)
        finally:
            self.combo_known_users.blockSignals(False)

    def apply_selected_user(self):
        username = self.combo_known_users.currentData()
        if not username:
            return
        self.inp_username.setText(username)
        self.inp_password.clear()
        self.inp_password.setFocus()

    def show_virtual_keyboard(self):
        if self.vkb is None:
            from ui.tools.virtual_keyboard import VirtualKeyboardDialog
            self.vkb = VirtualKeyboardDialog(self)
        
        # وضع التركيز تلقائياً على حقل اسم المستخدم إذا لم يكن هناك حقل محدد
        if not self.inp_username.hasFocus() and not self.inp_password.hasFocus():
            self.inp_username.setFocus()
            
        self.vkb.show()
        self.vkb.raise_() # إجبار الكيبورد على البقاء في المقدمة

    def handle_login(self):
        if not self.ensure_license_allows_login():
            return

        username = self.inp_username.text().strip()
        password = self.inp_password.text().strip()

        if not username or not password:
            QMessageBox.warning(self, "Attention", "Veuillez entrer le nom d'utilisateur et le mot de passe.")
            return

        # محاولة تسجيل الدخول
        user = self.data_manager.users.authenticate(username, password)

        if user:
            self.authenticated_user = user
            self.save_session(username, password, user)
            self.accept() # دالة القبول ستغلق الكيبورد تلقائياً
        else:
            QMessageBox.critical(self, "Erreur", "Nom d'utilisateur ou mot de passe incorrect.")
            self.inp_password.clear()
            self.inp_password.setFocus()

    def save_session(self, username, password, user=None):
        if self.chk_remember.isChecked():
            try:
                os.makedirs(RUNTIME_DIR, exist_ok=True)
                pwd_bytes = password.encode('utf-8')
                pwd_b64 = base64.b64encode(pwd_bytes).decode('utf-8')
                
                data = {"username": username, "token": pwd_b64}
                with open(SESSION_FILE, 'w') as f:
                    json.dump(data, f)
                save_saved_account(
                    username,
                    password,
                    (user or {}).get("full_name") or "",
                    (user or {}).get("role") or "",
                )
            except Exception as e:
                print(f"Erreur sauvegarde session: {e}")
        else:
            if os.path.exists(SESSION_FILE):
                os.remove(SESSION_FILE)
            if os.path.exists(LEGACY_SESSION_FILE):
                os.remove(LEGACY_SESSION_FILE)

    def load_session(self):
        session_file = SESSION_FILE if os.path.exists(SESSION_FILE) else LEGACY_SESSION_FILE
        if os.path.exists(session_file):
            try:
                with open(session_file, 'r') as f:
                    data = json.load(f)
                    
                username = data.get("username", "")
                token = data.get("token", "")
                
                if token:
                    password = base64.b64decode(token).decode('utf-8')
                else:
                    password = ""

                if username and password:
                    self.inp_username.setText(username)
                    self.inp_password.setText(password)
                    self.chk_remember.setChecked(True)
                    idx = self.combo_known_users.findData(username)
                    if idx >= 0:
                        self.combo_known_users.blockSignals(True)
                        self.combo_known_users.setCurrentIndex(idx)
                        self.combo_known_users.blockSignals(False)
            except Exception as e:
                print(f"Erreur chargement session: {e}")
