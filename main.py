# main.py

import sys
import logging
from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
from PySide6.QtCore import QThread

from database.base import Database
from database import LabDataManager 

from ui.main_window import MainWindow
from ui.login_dialog import LoginDialog 
from ui.tools.focus_filter import GlobalFocusSelectFilter

# استيراد تطبيق فلاسك بالاسم الجديد
from app import flask_app

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logging.getLogger("mysql.connector").setLevel(logging.WARNING)

class FlaskThread(QThread):
    def run(self):
        # استخدام flask_app بدلاً من app
        flask_app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)

def main():
    qt_app = QApplication(sys.argv)

    focus_filter = GlobalFocusSelectFilter()
    qt_app.installEventFilter(focus_filter)
    qt_app.setStyle("Fusion")

    # 1. اتصال قاعدة البيانات
    try:
        db = Database()
        with db.get_db_connection() as conn:
            logging.info("✅ Database connection established.")
    except Exception as e:
        QMessageBox.critical(None, "Fatal Error", f"Database Error:\n{e}")
        sys.exit(1)

    # 2. تحميل مدراء البيانات
    try:
        data_manager = LabDataManager(db)
    except Exception as e:
        QMessageBox.critical(None, "Error", f"Manager Init Error:\n{e}")
        sys.exit(1)

    # ---------------------------------------------------------
    # 🟢 التعديل: تشغيل سيرفر Flask هنا (قبل نافذة تسجيل الدخول)
    # ---------------------------------------------------------
    logging.info("🚀 Starting Flask Web Server in background...")
    flask_thread = FlaskThread()
    flask_thread.start()
    qt_app.flask_thread = flask_thread # حماية الـ Thread من الإغلاق
    # ---------------------------------------------------------

    # 3. إظهار شاشة تسجيل الدخول
    login_dialog = LoginDialog(data_manager)
    
    if login_dialog.exec() == QDialog.Accepted:
        current_user = login_dialog.authenticated_user
        logging.info(f"User Logged In: {current_user['username']} ({current_user['role']})")
        
        # 4. فتح الواجهة الرئيسية
        window = MainWindow(data_manager, current_user)
        window.show()
        
        sys.exit(qt_app.exec())
    else:
        logging.info("Login cancelled. Exiting.")
        sys.exit(0)

if __name__ == "__main__":
    main()