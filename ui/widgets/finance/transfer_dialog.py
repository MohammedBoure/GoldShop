from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, 
    QDoubleSpinBox, QPushButton, QMessageBox, QFrame, QLineEdit,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

class TransferDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Transfert de Fonds (Multi-Devises)")
        self.setFixedWidth(650)
        self.resize(650, 500)
        self.transfers_queue = [] # قائمة التحويلات المعلقة
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        # 1. المصدر والوجهة (عام للعملية كلها)
        top_frame = QFrame()
        top_frame.setStyleSheet("background-color: #f8f9fa; border: 1px solid #dcdde1; border-radius: 8px;")
        top_layout = QVBoxLayout(top_frame)
        
        hbox_locs = QHBoxLayout()
        
        # المصدر
        vbox_src = QVBoxLayout()
        vbox_src.addWidget(QLabel("<b>De (Source):</b>"))
        self.combo_from = QComboBox()
        vbox_src.addWidget(self.combo_from)
        hbox_locs.addLayout(vbox_src)

        arrow = QLabel("➜")
        arrow.setStyleSheet("font-size: 24px; color: #3498db; font-weight: bold; margin: 10px;")
        hbox_locs.addWidget(arrow)

        # الوجهة
        vbox_dst = QVBoxLayout()
        vbox_dst.addWidget(QLabel("<b>Vers (Destination):</b>"))
        self.combo_to = QComboBox()
        vbox_dst.addWidget(self.combo_to)
        hbox_locs.addLayout(vbox_dst)
        
        top_layout.addLayout(hbox_locs)
        layout.addWidget(top_frame)

        # 2. إضافة مبالغ للقائمة
        add_frame = QFrame()
        add_layout = QHBoxLayout(add_frame)
        add_layout.setContentsMargins(0, 0, 0, 0)
        
        self.combo_curr = QComboBox()
        self.combo_curr.setFixedWidth(120)
        
        self.spin_amount = QDoubleSpinBox()
        self.spin_amount.setRange(0, 999999999)
        self.spin_amount.setDecimals(2)
        self.spin_amount.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.spin_amount.setStyleSheet("font-size: 14px; font-weight: bold; padding: 5px; color: #2c3e50;")
        
        btn_add = QPushButton("Ajouter à la liste")
        btn_add.setIcon(qta.icon("fa5s.plus", color="white"))
        btn_add.setStyleSheet("background-color: #27ae60; color: white; padding: 8px; font-weight: bold;")
        btn_add.clicked.connect(self.add_to_queue)
        
        add_layout.addWidget(self.spin_amount)
        add_layout.addWidget(self.combo_curr)
        add_layout.addWidget(btn_add)
        
        layout.addWidget(QLabel("Montants à transférer:"))
        layout.addWidget(add_frame)

        # 3. جدول القائمة
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["Montant", "Devise", "Action"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        layout.addWidget(self.table)

        # 4. ملاحظة وزر التنفيذ
        layout.addWidget(QLabel("Note (Optionnel):"))
        self.inp_note = QLineEdit()
        self.inp_note.setPlaceholderText("Ex: Alimentation caisse matin...")
        layout.addWidget(self.inp_note)

        btn_transfer = QPushButton("Exécuter le Transfert")
        btn_transfer.setIcon(qta.icon("fa5s.check-double", color="white"))
        btn_transfer.setFixedHeight(45)
        btn_transfer.setCursor(Qt.PointingHandCursor)
        btn_transfer.setStyleSheet("""
            QPushButton {
                background-color: #2980b9; color: white; font-weight: bold; 
                font-size: 15px; border-radius: 5px;
            }
            QPushButton:hover { background-color: #3498db; }
        """)
        btn_transfer.clicked.connect(self.do_batch_transfer)
        layout.addWidget(btn_transfer)

        self.load_data()

    def load_data(self):
        locations = self.manager.treasury.get_all_locations(only_active=True)
        for loc in locations:
            icon = "🔒" if loc['type'] == 'SAFE' else "🖥️"
            self.combo_from.addItem(f"{icon} {loc['name']}", loc['id'])
            self.combo_to.addItem(f"{icon} {loc['name']}", loc['id'])
        
        if self.combo_to.count() > 1:
            self.combo_to.setCurrentIndex(1)

        currencies = self.manager.currencies.get_all_currencies()
        for curr in currencies:
            self.combo_curr.addItem(f"{curr['code']}", curr['id'])

    def add_to_queue(self):
        amount = self.spin_amount.value()
        curr_id = self.combo_curr.currentData()
        curr_text = self.combo_curr.currentText()
        
        if amount <= 0: return

        self.transfers_queue.append({
            'amount': amount,
            'currency_id': curr_id,
            'currency_code': curr_text
        })
        
        row = self.table.rowCount()
        self.table.insertRow(row)
        
        self.table.setItem(row, 0, QTableWidgetItem(f"{amount:,.2f}"))
        self.table.setItem(row, 1, QTableWidgetItem(curr_text))
        
        btn_del = QPushButton()
        btn_del.setIcon(qta.icon("fa5s.trash", color="#c0392b"))
        btn_del.setFlat(True)
        btn_del.clicked.connect(lambda _, r=row: self.remove_from_queue(r))
        self.table.setCellWidget(row, 2, btn_del)
        
        self.spin_amount.setValue(0)
        self.spin_amount.setFocus()

    def remove_from_queue(self, row):
        if 0 <= row < len(self.transfers_queue):
            del self.transfers_queue[row]
            self.table.removeRow(row)
            for i in range(self.table.rowCount()):
                btn = self.table.cellWidget(i, 2)
                if btn:
                    try: btn.clicked.disconnect() 
                    except: pass
                    btn.clicked.connect(lambda _, r=i: self.remove_from_queue(r))

    def do_batch_transfer(self):
        if not self.transfers_queue:
            QMessageBox.warning(self, "Erreur", "La liste de transfert est vide.")
            return

        src_id = self.combo_from.currentData()
        dst_id = self.combo_to.currentData()
        note = self.inp_note.text().strip()

        if src_id == dst_id:
            QMessageBox.warning(self, "Erreur", "La source et la destination sont identiques.")
            return

        final_list = []
        summary_text = ""
        for item in self.transfers_queue:
            final_list.append({
                'from_id': src_id,
                'to_id': dst_id,
                'currency_id': item['currency_id'],
                'amount': item['amount']
            })
            summary_text += f"- {item['amount']:,.2f} {item['currency_code']}\n"

        confirm = QMessageBox.question(self, "Confirmation de Transfert", 
            f"Confirmer le transfert de:\n{summary_text}\nDe: {self.combo_from.currentText()}\nVers: {self.combo_to.currentText()}",
            QMessageBox.Yes | QMessageBox.No)
        
        if confirm == QMessageBox.Yes:
            success, msg = self.manager.treasury.process_batch_transfer(final_list, 1, note)
            if success:
                QMessageBox.information(self, "Succès", msg)
                self.accept()
            else:
                QMessageBox.critical(self, "Erreur", msg)