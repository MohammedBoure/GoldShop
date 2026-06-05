LIGHT_QSS = """
QMainWindow, QWidget#AppRoot, QWidget { background: #f8fafc; color: #0f172a; font-family: 'Noto Sans Arabic', 'Segoe UI', Tahoma; font-size: 13px; }
QFrame#Sidebar { background: #ffffff; border-left: 1px solid #e5e7eb; }
QLabel#SidebarTitle { font-size: 21px; font-weight: 800; color: #111827; padding: 4px 2px 12px 2px; }
QLabel#SidebarSection { color: #64748b; font-size: 12px; font-weight: 700; padding: 8px 4px 4px 4px; }
QStackedWidget#ContentStack { background: #f8fafc; }
QPushButton { border: 0; border-radius: 8px; padding: 9px 12px; background: #e5e7eb; color: #111827; }
QPushButton:hover { background: #d1d5db; }
QPushButton#IconButton { background: #f1f5f9; color: #1e293b; font-size: 18px; padding: 0; }
QPushButton#IconButton:hover { background: #e2e8f0; }
QPushButton#PrimaryButton { background: #2563eb; color: white; font-weight: 700; }
QPushButton#PrimaryButton:hover { background: #1d4ed8; }
QPushButton#DangerButton { background: #dc2626; color: white; font-weight: 700; }
QPushButton#DangerButton:hover { background: #b91c1c; }
QPushButton#SuccessButton { background: #16a34a; color: white; font-weight: 700; }
QPushButton#SuccessButton:hover { background: #15803d; }
QPushButton#NavButton { text-align: right; background: transparent; border-radius: 8px; padding: 12px 14px; color: #334155; font-weight: 700; }
QPushButton#NavButton:hover { background: #f1f5f9; color: #111827; }
QPushButton#NavButton[active="true"] { background: #2563eb; color: white; }
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox, QTextEdit { background: #ffffff; border: 1px solid #d1d5db; border-radius: 8px; padding: 7px; selection-background-color: #2563eb; min-height: 26px; }
QTableWidget { background: white; border: 1px solid #e5e7eb; border-radius: 8px; gridline-color: #e5e7eb; alternate-background-color: #f8fafc; }
QHeaderView::section { background: #f1f5f9; padding: 9px; border: 0; font-weight: 800; color: #334155; }
QFrame#Card { background: #ffffff; border: 1px solid #e5e7eb; border-radius: 8px; }
QLabel#PageTitle { font-size: 24px; font-weight: 800; color: #111827; padding: 8px 0; }
QLabel#KpiValue { font-size: 22px; font-weight: 800; color: #2563eb; }
QLabel#SectionTitle { font-size: 15px; font-weight: 800; color: #111827; padding-bottom: 6px; }
QPushButton#FilterButton { background: #f1f5f9; color: #334155; font-weight: 700; }
QPushButton#FilterButton:hover { background: #e2e8f0; }
QPushButton#FilterButton:checked { background: #2563eb; color: white; }
QListWidget#DashboardList { background: transparent; border: 0; outline: 0; color: #334155; }
QListWidget#DashboardList::item { padding: 7px 4px; border-bottom: 1px solid #f1f5f9; }
QScrollArea { border: 0; background: transparent; }
"""

DARK_QSS = """
QMainWindow, QWidget#AppRoot, QWidget { background: #0f172a; color: #e5e7eb; font-family: 'Noto Sans Arabic', 'Segoe UI', Tahoma; font-size: 13px; }
QFrame#Sidebar { background: #111827; border-left: 1px solid #374151; }
QLabel#SidebarTitle { font-size: 21px; font-weight: 800; color: #f9fafb; padding: 4px 2px 12px 2px; }
QLabel#SidebarSection { color: #94a3b8; font-size: 12px; font-weight: 700; padding: 8px 4px 4px 4px; }
QStackedWidget#ContentStack { background: #0f172a; }
QPushButton { border: 0; border-radius: 8px; padding: 9px 12px; background: #374151; color: #f9fafb; }
QPushButton:hover { background: #4b5563; }
QPushButton#IconButton { background: #1f2937; color: #f9fafb; font-size: 18px; padding: 0; }
QPushButton#IconButton:hover { background: #374151; }
QPushButton#PrimaryButton { background: #2563eb; color: white; font-weight: 700; }
QPushButton#PrimaryButton:hover { background: #1d4ed8; }
QPushButton#DangerButton { background: #dc2626; color: white; font-weight: 700; }
QPushButton#DangerButton:hover { background: #b91c1c; }
QPushButton#SuccessButton { background: #16a34a; color: white; font-weight: 700; }
QPushButton#SuccessButton:hover { background: #15803d; }
QPushButton#NavButton { text-align: right; background: transparent; border-radius: 8px; padding: 12px 14px; color: #cbd5e1; font-weight: 700; }
QPushButton#NavButton:hover { background: #1f2937; color: #f9fafb; }
QPushButton#NavButton[active="true"] { background: #2563eb; color: white; }
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox, QTextEdit { background: #111827; color: #e5e7eb; border: 1px solid #4b5563; border-radius: 8px; padding: 7px; min-height: 26px; }
QTableWidget { background: #111827; color: #e5e7eb; border: 1px solid #374151; border-radius: 8px; gridline-color: #374151; alternate-background-color: #0f172a; }
QHeaderView::section { background: #1f2937; padding: 9px; border: 0; font-weight: 800; color: #e5e7eb; }
QFrame#Card { background: #111827; border: 1px solid #374151; border-radius: 8px; }
QLabel#PageTitle { font-size: 24px; font-weight: 800; color: #f9fafb; padding: 8px 0; }
QLabel#KpiValue { font-size: 22px; font-weight: 800; color: #60a5fa; }
QLabel#SectionTitle { font-size: 15px; font-weight: 800; color: #f9fafb; padding-bottom: 6px; }
QPushButton#FilterButton { background: #1f2937; color: #cbd5e1; font-weight: 700; }
QPushButton#FilterButton:hover { background: #374151; }
QPushButton#FilterButton:checked { background: #2563eb; color: white; }
QListWidget#DashboardList { background: transparent; border: 0; outline: 0; color: #cbd5e1; }
QListWidget#DashboardList::item { padding: 7px 4px; border-bottom: 1px solid #1f2937; }
QScrollArea { border: 0; background: transparent; }
"""


def stylesheet(theme: str) -> str:
    return DARK_QSS if theme == "dark" else LIGHT_QSS
