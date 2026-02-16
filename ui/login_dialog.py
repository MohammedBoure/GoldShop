# ui/login_dialog.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, 
    QMessageBox, QFrame, QHBoxLayout, QCheckBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
import qtawesome as qta
import json
import os
import base64
import logging

SESSION_FILE = "session.json"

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

        self.setWindowTitle("Connexion - GoldShop")
        self.setFixedSize(400, 500)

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
        self.load_session()

    def init_ui(self):
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QLineEdit { 
                padding: 10px; border: 1px solid #ccc; border-radius: 5px; font-size: 14px; 
            }
            QLineEdit:focus { border: 2px solid #d4af37; }
            QPushButton {
                background-color: #d4af37; color: white; font-weight: bold; 
                padding: 12px; border-radius: 5px; font-size: 15px;
            }
            QPushButton:hover { background-color: #b3922d; }
            QPushButton#btn_cancel {
                background-color: transparent; color: #7f8c8d; border: none;
            }
            QPushButton#btn_cancel:hover { color: #c0392b; }
            QCheckBox { font-size: 13px; color: #555; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(15)

        # 1. الشعار
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon('fa5s.gem', color='#d4af37').pixmap(80, 80))
        lbl_icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_icon)

        # 2. العنوان
        lbl_title = QLabel("Bienvenue")
        lbl_title.setAlignment(Qt.AlignCenter)
        lbl_title.setStyleSheet("font-size: 26px; font-weight: bold; color: #2c3e50; margin-bottom: 10px;")
        layout.addWidget(lbl_title)

        # 3. حقول الإدخال
        self.inp_username = QLineEdit()
        self.inp_username.setPlaceholderText("Nom d'utilisateur")
        self.inp_username.setClearButtonEnabled(True)
        
        self.inp_password = QLineEdit()
        self.inp_password.setPlaceholderText("Mot de passe")
        self.inp_password.setEchoMode(QLineEdit.Password)
        self.inp_password.setClearButtonEnabled(True)
        self.inp_password.returnPressed.connect(self.handle_login)

        layout.addWidget(self.inp_username)
        layout.addWidget(self.inp_password)

        # 4. خيار حفظ الجلسة (Check Box)
        self.chk_remember = QCheckBox("Se souvenir de moi")
        self.chk_remember.setCursor(Qt.PointingHandCursor)
        layout.addWidget(self.chk_remember)

        # 5. الأزرار
        self.btn_login = QPushButton("Se connecter")
        self.btn_login.setCursor(Qt.PointingHandCursor)
        self.btn_login.clicked.connect(self.handle_login)
        
        self.btn_cancel = QPushButton("Annuler / Fermer")
        self.btn_cancel.setObjectName("btn_cancel")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.reject)

        layout.addWidget(self.btn_login)
        layout.addWidget(self.btn_cancel)
        
        layout.addStretch()

    def handle_login(self):
        username = self.inp_username.text().strip()
        password = self.inp_password.text().strip()

        if not username or not password:
            QMessageBox.warning(self, "Attention", "Veuillez entrer le nom d'utilisateur et le mot de passe.")
            return

        # محاولة تسجيل الدخول
        user = self.data_manager.users.authenticate(username, password)

        if user:
            self.authenticated_user = user
            self.save_session(username, password) # حفظ الجلسة إذا تم الاختيار
            self.accept()
        else:
            QMessageBox.critical(self, "Erreur", "Nom d'utilisateur ou mot de passe incorrect.")
            self.inp_password.clear()
            self.inp_password.setFocus()

    def save_session(self, username, password):
        """حفظ أو حذف الجلسة بناءً على الـ CheckBox"""
        if self.chk_remember.isChecked():
            try:
                # تشفير بسيط لكلمة المرور (Base64) لتجنب النص الصريح
                pwd_bytes = password.encode('utf-8')
                pwd_b64 = base64.b64encode(pwd_bytes).decode('utf-8')
                
                data = {"username": username, "token": pwd_b64}
                with open(SESSION_FILE, 'w') as f:
                    json.dump(data, f)
            except Exception as e:
                print(f"Erreur sauvegarde session: {e}")
        else:
            # إذا أزال العلامة، نحذف الملف
            if os.path.exists(SESSION_FILE):
                os.remove(SESSION_FILE)

    def load_session(self):
        """تحميل الجلسة عند بدء التشغيل"""
        if os.path.exists(SESSION_FILE):
            try:
                with open(SESSION_FILE, 'r') as f:
                    data = json.load(f)
                    
                username = data.get("username", "")
                token = data.get("token", "")
                
                # فك التشفير
                if token:
                    password = base64.b64decode(token).decode('utf-8')
                else:
                    password = ""

                if username and password:
                    self.inp_username.setText(username)
                    self.inp_password.setText(password)
                    self.chk_remember.setChecked(True)
            except Exception as e:
                print(f"Erreur chargement session: {e}")