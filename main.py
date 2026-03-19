# main.py

import sys
import logging
from PySide6.QtWidgets import QApplication, QMessageBox, QDialog

from database.base import Database
from database import LabDataManager 

from ui.main_window import MainWindow
from ui.login_dialog import LoginDialog 
from ui.tools.focus_filter import GlobalFocusSelectFilter

# إعداد السجلات
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)


logging.getLogger("mysql.connector").setLevel(logging.WARNING)

def main():
    app = QApplication(sys.argv)

    focus_filter = GlobalFocusSelectFilter()
    app.installEventFilter(focus_filter)
    
    app.setStyle("Fusion")

    # 1. اتصال قاعدة البيانات
    try:
        db = Database()
        # فحص سريع للاتصال
        with db.get_db_connection() as conn:
            logging.info("✅ Database connection established.")
    except Exception as e:
        QMessageBox.critical(None, "Fatal Error", f"Database Error:\n{e}")
        sys.exit(1)

    # 2. تحميل مدير البيانات (بما في ذلك User Manager)
    try:
        data_manager = LabDataManager(db)
    except Exception as e:
        QMessageBox.critical(None, "Error", f"Manager Init Error:\n{e}")
        sys.exit(1)

    # 3. إظهار شاشة تسجيل الدخول
    login_dialog = LoginDialog(data_manager)
    
    if login_dialog.exec() == QDialog.Accepted:
        # إذا تم تسجيل الدخول بنجاح
        current_user = login_dialog.authenticated_user
        logging.info(f"User Logged In: {current_user['username']} ({current_user['role']})")
        
        # 4. تشغيل الواجهة الرئيسية وتمرير المستخدم الحقيقي
        window = MainWindow(data_manager, current_user)
        window.show()
        
        sys.exit(app.exec())
    else:
        # إذا أغلق المستخدم نافذة الدخول
        logging.info("Login cancelled. Exiting.")
        sys.exit(0)

if __name__ == "__main__":
    main()