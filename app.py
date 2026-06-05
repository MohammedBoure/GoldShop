from __future__ import annotations

import sys
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from config import APP_NAME
from db.schema import initialize_database
from ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setLayoutDirection(Qt.RightToLeft)

    try:
        initialize_database()
    except Exception as exc:
        QMessageBox.critical(None, "??? ????? ????????", f"???? ????? ????? MySQL:\n{exc}")
        return 1

    window = MainWindow()
    window.resize(1320, 820)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
