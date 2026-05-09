# main.py

import sys
import logging
from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
from PySide6.QtCore import QThread, QTimer

from database.base import Database
from database import LabDataManager 

from ui.login_dialog import LoginDialog 
from ui.tools.control_geometry_filter import GlobalControlGeometryFilter
from ui.tools.focus_filter import GlobalFocusSelectFilter
from ui.tools.table_display_filter import GlobalTableDisplayFilter
from ui.tools.touch_scroll_filter import GlobalTouchScrollFilter

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logging.getLogger("mysql.connector").setLevel(logging.WARNING)

class FlaskThread(QThread):
    def run(self):
        from app import flask_app
        flask_app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)


def start_flask_server(qt_app):
    if hasattr(qt_app, "flask_thread"):
        return
    logging.info("🚀 Starting Flask Web Server in background...")
    flask_thread = FlaskThread()
    flask_thread.start()
    qt_app.flask_thread = flask_thread

def main():
    qt_app = QApplication(sys.argv)

    focus_filter = GlobalFocusSelectFilter()
    qt_app.installEventFilter(focus_filter)
    qt_app.focus_filter = focus_filter

    table_display_filter = GlobalTableDisplayFilter()
    qt_app.installEventFilter(table_display_filter)
    qt_app.table_display_filter = table_display_filter

    touch_scroll_filter = GlobalTouchScrollFilter()
    qt_app.installEventFilter(touch_scroll_filter)
    qt_app.touch_scroll_filter = touch_scroll_filter

    control_geometry_filter = GlobalControlGeometryFilter()
    qt_app.installEventFilter(control_geometry_filter)
    qt_app.control_geometry_filter = control_geometry_filter

    qt_app.setStyle("Fusion")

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

    login_dialog = LoginDialog(data_manager)
    
    if login_dialog.exec() == QDialog.Accepted:
        current_user = login_dialog.authenticated_user
        logging.info(f"User Logged In: {current_user['username']} ({current_user['role']})")
        
        from ui.main_window import MainWindow
        window = MainWindow(data_manager, current_user)
        window.show()
        QTimer.singleShot(1500, lambda: start_flask_server(qt_app))
        
        sys.exit(qt_app.exec())
    else:
        logging.info("Login cancelled. Exiting.")
        sys.exit(0)

if __name__ == "__main__":
    main()
