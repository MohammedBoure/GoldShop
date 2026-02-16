# ui/widgets/master_data/metals_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QDoubleSpinBox, 
    QFormLayout, QGroupBox, QMessageBox
)
from PySide6.QtCore import Qt
import qtawesome as qta

class MetalsTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        # التنسيق الرئيسي أفقي: الجدول يمين، النموذج يسار
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # --- 1. Zone Tableau (Gauche ou Droite selon la langue, ici Gauche pour FR) ---
        table_layout = QVBoxLayout()
        
        # Barre d'outils Tableau
        btn_layout = QHBoxLayout()
        self.btn_refresh = QPushButton("Actualiser")
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.clicked.connect(self.load_data)
        
        self.btn_delete = QPushButton("Supprimer la sélection")
        self.btn_delete.setIcon(qta.icon("fa5s.trash", color="#e74c3c"))
        self.btn_delete.setProperty("class", "btn_danger") # Style Rouge
        self.btn_delete.clicked.connect(self.delete_metal)

        btn_layout.addWidget(self.btn_refresh)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_delete)
        
        table_layout.addLayout(btn_layout)

        # Configuration du Tableau
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Désignation (Nom)", "Pureté (‰)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.clicked.connect(self.on_table_click)
        
        table_layout.addWidget(self.table)
        
        # --- 2. Zone Formulaire (Droite) ---
        form_container = QGroupBox("Détails du Métal")
        form_container.setFixedWidth(350)
        form_layout = QVBoxLayout(form_container)
        
        form = QFormLayout()
        form.setVerticalSpacing(15)
        
        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("Ex: Or 18k (750)")
        
        self.inp_purity = QDoubleSpinBox()
        self.inp_purity.setRange(0, 1000)
        self.inp_purity.setDecimals(1)
        self.inp_purity.setValue(750.0)
        self.inp_purity.setSuffix(" ‰") # Per thousand
        
        self.inp_desc = QLineEdit()
        self.inp_desc.setPlaceholderText("Description optionnelle...")

        form.addRow("Désignation:", self.inp_name)
        form.addRow("Pureté (Titre):", self.inp_purity)
        form.addRow("Description:", self.inp_desc)
        
        form_layout.addLayout(form)
        
        # Boutons Formulaire
        self.btn_save = QPushButton("Enregistrer")
        self.btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        self.btn_save.setProperty("class", "btn_primary") # Style Or
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.clicked.connect(self.save_metal)
        
        self.btn_clear = QPushButton("Nouveau / Annuler")
        self.btn_clear.clicked.connect(self.clear_form)
        
        self.current_edit_id = None 

        form_layout.addSpacing(20)
        form_layout.addWidget(self.btn_save)
        form_layout.addWidget(self.btn_clear)
        form_layout.addStretch()

        # Assemblage
        layout.addLayout(table_layout, stretch=1) # Tableau prend l'espace
        layout.addWidget(form_container)
        
        self.load_data()

    def load_data(self):
        """Chargement des données depuis la base"""
        self.table.setRowCount(0)
        metals = self.manager.metal_types.get_all_metal_types()
        
        for row_idx, metal in enumerate(metals):
            self.table.insertRow(row_idx)
            
            # ID
            id_item = QTableWidgetItem(str(metal['id']))
            id_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_idx, 0, id_item)
            
            # Name
            name_item = QTableWidgetItem(str(metal['name']))
            name_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row_idx, 1, name_item)
            
            # Purity
            purity_item = QTableWidgetItem(str(metal['purity_value']))
            purity_item.setTextAlignment(Qt.AlignCenter)
            purity_item.setData(Qt.UserRole, metal) # Stocker l'objet complet
            self.table.setItem(row_idx, 2, purity_item)

    def save_metal(self):
        name = self.inp_name.text().strip()
        purity = self.inp_purity.value()
        desc = self.inp_desc.text().strip()
        
        if not name:
            QMessageBox.warning(self, "Attention", "Veuillez entrer une désignation pour le métal.")
            return

        try:
            if self.current_edit_id:
                # Mise à jour
                success = self.manager.metal_types.update_metal_type(self.current_edit_id, name, purity, desc)
                if success:
                    QMessageBox.information(self, "Succès", "Données mises à jour avec succès.")
            else:
                # Ajout
                new_id = self.manager.metal_types.add_metal_type(name, purity, desc)
                if new_id:
                    QMessageBox.information(self, "Succès", "Nouveau métal ajouté avec succès.")
            
            self.clear_form()
            self.load_data()
            
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Une erreur est survenue:\n{e}")

    def delete_metal(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Sélection", "Veuillez sélectionner une ligne à supprimer.")
            return
            
        metal_id = int(self.table.item(row, 0).text())
        name = self.table.item(row, 1).text()
        
        confirm = QMessageBox.question(self, "Confirmation", 
                                       f"Êtes-vous sûr de vouloir supprimer '{name}' ?", 
                                       QMessageBox.Yes | QMessageBox.No)
        
        if confirm == QMessageBox.Yes:
            if self.manager.metal_types.delete_metal_type(metal_id):
                self.load_data()
                self.clear_form()
            else:
                QMessageBox.warning(self, "Erreur", "Impossible de supprimer (Probablement lié à des articles en stock).")

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        
        item = self.table.item(row, 2)
        data = item.data(Qt.UserRole)
        
        if data:
            self.current_edit_id = data['id']
            self.inp_name.setText(data['name'])
            self.inp_purity.setValue(float(data['purity_value']))
            self.inp_desc.setText(data.get('description', ''))
            
            self.btn_save.setText("Modifier")
            # يمكنك تغيير لون الزر للإشارة إلى التعديل إذا أردت
            # self.btn_save.setProperty("class", "btn_warning")

    def clear_form(self):
        self.current_edit_id = None
        self.inp_name.clear()
        self.inp_purity.setValue(750.0)
        self.inp_desc.clear()
        self.btn_save.setText("Enregistrer")
    
    def refresh_data(self):
        self.load_data()