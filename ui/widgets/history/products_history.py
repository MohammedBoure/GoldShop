
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QFrame, QSplitter, QDateEdit, 
    QComboBox, QGroupBox, QTabWidget, QHeaderView, QAbstractItemView
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont, QIcon
import qtawesome as qta
import datetime


class ProductHistoryTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # Filter
        filter_layout = QHBoxLayout()
        self.inp_search = QFrame() # Placeholder
        btn_refresh = QPushButton("Recharger l'historique produits")
        btn_refresh.clicked.connect(self.load_data)
        filter_layout.addWidget(btn_refresh)
        filter_layout.addStretch()
        layout.addLayout(filter_layout)
        
        # Table
        self.table = QTableWidget()
        cols = ["Date", "Utilisateur", "Action", "Produit", "Ancienne Val.", "Nouvelle Val.", "Notes"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        
        layout.addWidget(self.table)
        
        # Load initially
        self.load_data()
        
    def load_data(self):
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT ph.*, u.username, i.name as product_name
                    FROM ProductHistory ph
                    LEFT JOIN Users u ON ph.user_id = u.id
                    LEFT JOIN Inventory i ON ph.inventory_id = i.id
                    ORDER BY ph.action_date DESC LIMIT 100
                """
                cursor.execute(query)
                rows = cursor.fetchall()
            
            self.table.setRowCount(0)
            for r, row in enumerate(rows):
                self.table.insertRow(r)
                self.table.setItem(r, 0, QTableWidgetItem(str(row['action_date'])))
                self.table.setItem(r, 1, QTableWidgetItem(row['username'] or "Système"))
                self.table.setItem(r, 2, QTableWidgetItem(row['action_type']))
                self.table.setItem(r, 3, QTableWidgetItem(row['product_name'] or "Inconnu"))
                self.table.setItem(r, 4, QTableWidgetItem(str(row['old_value'])))
                self.table.setItem(r, 5, QTableWidgetItem(str(row['new_value'])))
                self.table.setItem(r, 6, QTableWidgetItem(row['notes']))
        except Exception as e:
            print(f"Erreur historique produits: {e}")

