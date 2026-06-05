LIGHT_QSS = """
QMainWindow, QWidget { background: #f8fafc; color: #0f172a; font-family: 'Noto Sans Arabic', 'Segoe UI', Tahoma; font-size: 13px; }
QFrame#Sidebar { background: #ffffff; border-left: 1px solid #e5e7eb; }
QPushButton { border: 0; border-radius: 8px; padding: 9px 12px; background: #e5e7eb; color: #111827; }
QPushButton:hover { background: #d1d5db; }
QPushButton#PrimaryButton { background: #2563eb; color: white; }
QPushButton#PrimaryButton:hover { background: #1d4ed8; }
QPushButton#DangerButton { background: #dc2626; color: white; }
QPushButton#SuccessButton { background: #16a34a; color: white; }
QPushButton#NavButton { text-align: right; background: transparent; border-radius: 8px; padding: 12px 14px; }
QPushButton#NavButton:hover { background: #f1f5f9; }
QPushButton#NavButton[active="true"] { background: #2563eb; color: white; }
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox, QTextEdit { background: #ffffff; border: 1px solid #d1d5db; border-radius: 8px; padding: 7px; selection-background-color: #2563eb; }
QTableWidget { background: white; border: 1px solid #e5e7eb; border-radius: 8px; gridline-color: #e5e7eb; }
QHeaderView::section { background: #f1f5f9; padding: 9px; border: 0; font-weight: 700; }
QFrame#Card { background: #ffffff; border: 1px solid #e5e7eb; border-radius: 8px; }
QLabel#PageTitle { font-size: 24px; font-weight: 800; }
QLabel#KpiValue { font-size: 22px; font-weight: 800; color: #2563eb; }
"""

DARK_QSS = """
QMainWindow, QWidget { background: #0f172a; color: #e5e7eb; font-family: 'Noto Sans Arabic', 'Segoe UI', Tahoma; font-size: 13px; }
QFrame#Sidebar { background: #111827; border-left: 1px solid #374151; }
QPushButton { border: 0; border-radius: 8px; padding: 9px 12px; background: #374151; color: #f9fafb; }
QPushButton:hover { background: #4b5563; }
QPushButton#PrimaryButton { background: #2563eb; color: white; }
QPushButton#DangerButton { background: #dc2626; color: white; }
QPushButton#SuccessButton { background: #16a34a; color: white; }
QPushButton#NavButton { text-align: right; background: transparent; border-radius: 8px; padding: 12px 14px; }
QPushButton#NavButton:hover { background: #1f2937; }
QPushButton#NavButton[active="true"] { background: #2563eb; color: white; }
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox, QTextEdit { background: #111827; color: #e5e7eb; border: 1px solid #4b5563; border-radius: 8px; padding: 7px; }
QTableWidget { background: #111827; color: #e5e7eb; border: 1px solid #374151; border-radius: 8px; gridline-color: #374151; }
QHeaderView::section { background: #1f2937; padding: 9px; border: 0; font-weight: 700; }
QFrame#Card { background: #111827; border: 1px solid #374151; border-radius: 8px; }
QLabel#PageTitle { font-size: 24px; font-weight: 800; }
QLabel#KpiValue { font-size: 22px; font-weight: 800; color: #60a5fa; }
"""


def stylesheet(theme: str) -> str:
    return DARK_QSS if theme == "dark" else LIGHT_QSS
