# ui/widgets/sales/invoice_dialogs.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLabel, QLineEdit, QCheckBox, QComboBox,
    QMessageBox
)
from PySide6.QtCore import Qt
import qtawesome as qta

from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from ui.tools.invoice_generator import PdfHelper


class AddNoteDialog(QDialog):
    """
    نافذة بسيطة لإدخال نص ملاحظة جديدة وحفظها في قاعدة البيانات.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ajouter une nouvelle note")
        self.resize(450, 180)
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QLabel { font-size: 14px; font-weight: bold; color: #2c3e50; }
            QLineEdit { 
                font-size: 15px; 
                padding: 10px; 
                border-radius: 8px; 
                border: 1px solid #bdc3c7; 
                background-color: #f8f9fa; 
            }
            QLineEdit:focus { border: 2px solid #3498db; }
        """)
        self.vkb = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        lbl = QLabel("Saisissez le texte de la nouvelle note :")
        layout.addWidget(lbl)

        self.input_note = QLineEdit()
        self.input_note.setPlaceholderText("Ex: Produit sans garantie...")
        layout.addWidget(self.input_note)

        btn_layout = QHBoxLayout()

        btn_kb = QPushButton(" ⌨️ Clavier")
        btn_kb.setCursor(Qt.PointingHandCursor)
        btn_kb.setStyleSheet("""
            QPushButton {
                background-color: #34495e; color: white; border-radius: 8px;
                padding: 10px 15px; font-weight: bold; font-size: 13px;
            }
            QPushButton:hover { background-color: #2c3e50; }
        """)
        btn_kb.clicked.connect(self.show_vkb)

        btn_ok = QPushButton(" Confirmer")
        btn_ok.setCursor(Qt.PointingHandCursor)
        btn_ok.setStyleSheet("""
            QPushButton {
                background-color: #27ae60; color: white; border-radius: 8px;
                padding: 10px 15px; font-weight: bold; font-size: 13px;
            }
            QPushButton:hover { background-color: #2ecc71; }
        """)
        btn_ok.clicked.connect(self.accept)

        btn_cancel = QPushButton(" Annuler")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c; color: white; border-radius: 8px;
                padding: 10px 15px; font-weight: bold; font-size: 13px;
            }
            QPushButton:hover { background-color: #c0392b; }
        """)
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_kb)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        layout.addLayout(btn_layout)

    def show_vkb(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def get_text(self) -> str:
        return self.input_note.text().strip()


# ---------------------------------------------------------------------------

class InvoiceItemsDialog(QDialog):
    """
    نافذة تسمح باختيار ملاحظات لكل سطر منتج قبل توليد الفاتورة،
    مع خيار إضافة ملاحظات جديدة إلى قاعدة البيانات مباشرةً.
    """

    def __init__(self, sale_details, manager, parent=None):
        super().__init__(parent)
        self.sale_details = sale_details
        self.manager = manager
        self.inputs = []

        self.saved_notes = [""] + self.manager.invoice_notes.get_all_notes()

        self.setWindowTitle("📝 Détails de la Facture")
        self.resize(700, 480)
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QComboBox { 
                font-size: 14px; padding: 6px; border-radius: 6px;
                border: 1px solid #e0e0e0; background-color: #f8f9fa;
            }
            QComboBox:focus { border: 2px solid #3498db; }
            QComboBox::drop-down { border: none; width: 25px; }
            QTableWidget { border: 1px solid #eee; border-radius: 8px; }
            QHeaderView::section {
                background-color: #f8f9fa; font-weight: bold; padding: 8px; border: none;
            }
            QPushButton#btnAddNote {
                background-color: #2ecc71; color: white; font-weight: bold;
                border-radius: 6px; padding: 6px 15px; font-size: 13px;
            }
            QPushButton#btnAddNote:hover { background-color: #27ae60; }
        """)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # Header
        header_layout = QHBoxLayout()
        lbl_title = QLabel(f"Articles pour la Vente #{self.sale_details.get('id', 0):05d}")
        lbl_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c3e50;")
        header_layout.addWidget(lbl_title)
        header_layout.addStretch()

        btn_add_note = QPushButton("➕ Ajouter une nouvelle note")
        btn_add_note.setObjectName("btnAddNote")
        btn_add_note.setCursor(Qt.PointingHandCursor)
        btn_add_note.clicked.connect(self.add_new_note_to_db)
        header_layout.addWidget(btn_add_note)
        layout.addLayout(header_layout)

        # Items table
        items = self.sale_details.get('items', [])
        self.table = QTableWidget(len(items), 2)
        self.table.setHorizontalHeaderLabels(["Article", "Choisir une note existante"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QTableWidget.NoSelection)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)

        for row, item in enumerate(items):
            item_name = item.get('item_name') or item.get('name') or 'Article'
            cell_name = QTableWidgetItem(item_name)
            cell_name.setFlags(cell_name.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 0, cell_name)

            combo_box = QComboBox()
            combo_box.setEditable(False)
            combo_box.addItems(self.saved_notes)
            self.table.setCellWidget(row, 1, combo_box)
            self.inputs.append(combo_box)
            self.table.setRowHeight(row, 45)

        layout.addWidget(self.table)

        # Show history checkbox
        self.chk_show_history = QCheckBox(
            " 📋 Afficher l'historique des versements (Détails des acomptes)"
        )
        _, pdf_cfg = PdfHelper.load_pdf_config()
        self.chk_show_history.setChecked(pdf_cfg["display"].get("show_history", True))
        self.chk_show_history.setCursor(Qt.PointingHandCursor)
        self.chk_show_history.setStyleSheet(
            "font-size: 14px; font-weight: bold; color: #34495e; padding: 5px;"
        )
        layout.addWidget(self.chk_show_history)

        # Generate button
        btn_generate = QPushButton(" Générer la Facture")
        btn_generate.setIcon(qta.icon("fa5s.file-pdf", color="white"))
        btn_generate.setFixedHeight(45)
        btn_generate.setCursor(Qt.PointingHandCursor)
        btn_generate.setStyleSheet("""
            QPushButton {
                background-color: #3498db; color: white;
                font-weight: bold; border-radius: 8px; font-size: 15px;
            }
            QPushButton:hover { background-color: #2980b9; }
        """)
        btn_generate.clicked.connect(self.accept)
        layout.addWidget(btn_generate)

    def add_new_note_to_db(self):
        dialog = AddNoteDialog(self)
        if dialog.exec() == QDialog.Accepted:
            new_note = dialog.get_text()
            if new_note:
                if self.manager.invoice_notes.add_note(new_note):
                    QMessageBox.information(self, "Succès", "La note a été ajoutée au système avec succès.")
                    self.saved_notes.append(new_note)
                    self.saved_notes.sort()
                    for combo in self.inputs:
                        combo.clear()
                        combo.addItems(self.saved_notes)
                        combo.setCurrentText(new_note)
                else:
                    QMessageBox.warning(self, "Erreur", "Une erreur s'est produite ou la note existe déjà.")

    def get_modified_items(self) -> list:
        items = self.sale_details.get('items', [])
        modified_items = []
        for row, item in enumerate(items):
            new_item = dict(item)
            new_item['custom_note'] = self.inputs[row].currentText().strip()
            modified_items.append(new_item)
        return modified_items

    def should_show_history(self) -> bool:
        return self.chk_show_history.isChecked()
