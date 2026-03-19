# ui/widgets/settings/settings_tab.py

import os
import json
import datetime
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
    QGroupBox, QFormLayout, QLineEdit, QTextEdit, QMessageBox, 
    QFileDialog, QTabWidget, QSpinBox, QSlider, QComboBox,
    QInputDialog 
)
from PySide6.QtCore import Qt
from PySide6.QtPrintSupport import QPrinterInfo 
import qtawesome as qta
import sys 

from .label_printer_tab import LabelPrinterSettingsTab 

CONFIG_FILE = "config.json"

class SettingsTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        self.config = {
            "shop_name": "Bijouterie GoldShop",
            "shop_address": "Adresse du magasin",
            "shop_phone": "0555 00 00 00",
            "shop_rc": "",
            "shop_nif": "",
            "receipt_header": "Bienvenue chez GoldShop",
            "receipt_footer": "Merci de votre visite !",
            "printer_name": "",
            "invoice_path": "./factures",
            "currency": "DA",
            "backup_path": "./backups",
            "theme": "Standard (Gold)",
            "zoom_level": 100,
            "animations": True,
            "default_gold_purity": 730.0,   # 🟢 القيمة الافتراضية للذهب
            "default_silver_purity": 925.0, # 🟢 القيمة الافتراضية للفضة
            
            "label_config": {
                "server": {"port": 38476},
                "printer_name": "", 
                "label": {"width_mm": 80, "height_mm": 10, "gap_mm": 3},
                "print_area": {"x_pos_mm": 0, "y_pos_mm": 0},
                "elements": {
                    "product_name": {"show": True, "center_x_mm": 15, "y_pos_mm": 1, "font_size": 16},
                    "price": {"show": True, "center_x_mm": 15, "y_pos_mm": 4.5, "font_size": 20},
                    "barcode": {"show": True, "center_x_mm": 36, "y_pos_mm": 1, "module_width_mm": 0.125, "height_mm": 4},
                    "barcode_text": {"show": False, "center_x_mm": 48, "y_pos_mm": 9, "font_size": 0}
                }
            }
        }
        
        self.load_config()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #bdc3c7; background: white; border-radius: 3px; }
            QTabBar::tab { background: #f0f0f0; color: #333; padding: 8px 15px; margin-right: 2px; }
            QTabBar::tab:selected { background: white; border-top: 2px solid #e67e22; font-weight: bold; }
        """)

        self.tab_general = self.create_general_tab()
        self.tabs.addTab(self.tab_general, qta.icon("fa5s.sliders-h"), "Général")

        self.tab_graphics = self.create_graphics_tab()
        self.tabs.addTab(self.tab_graphics, qta.icon("fa5s.desktop"), "Affichage")
        
        self.tab_label_printer = LabelPrinterSettingsTab(self.config["label_config"], self.save_config)
        self.tabs.addTab(self.tab_label_printer, qta.icon("fa5s.tags"), "Imprimante Étiquettes")

        self.tab_db = self.create_db_tab()
        self.tabs.addTab(self.tab_db, qta.icon("fa5s.database"), "Base de Données")

        layout.addWidget(self.tabs)

    def get_system_printers(self):
        try: return QPrinterInfo.availablePrinterNames()
        except: return []

    def create_general_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        grp_shop = QGroupBox("Informations du Magasin (Entête Facture)")
        form_shop = QFormLayout(grp_shop)
        
        self.inp_shop_name = QLineEdit(self.config.get("shop_name", ""))
        self.inp_shop_address = QLineEdit(self.config.get("shop_address", ""))
        self.inp_shop_phone = QLineEdit(self.config.get("shop_phone", ""))
        self.inp_shop_rc = QLineEdit(self.config.get("shop_rc", ""))
        self.inp_shop_nif = QLineEdit(self.config.get("shop_nif", ""))
        self.inp_currency = QLineEdit(self.config.get("currency", "DA"))
        
        form_shop.addRow("Nom du Magasin:", self.inp_shop_name)
        form_shop.addRow("Adresse:", self.inp_shop_address)
        form_shop.addRow("Téléphone:", self.inp_shop_phone)
        form_shop.addRow("N° Registre Commerce (RC):", self.inp_shop_rc)
        form_shop.addRow("Numéro d'Identification Fiscale (NIF):", self.inp_shop_nif)
        form_shop.addRow("Devise Principale:", self.inp_currency)
        
        layout.addWidget(grp_shop)

        grp_print = QGroupBox("Paramètres d'Impression (A5 / A4)")
        form_print = QFormLayout(grp_print)
        
        self.cmb_receipt_printer = QComboBox()
        self.cmb_receipt_printer.addItems(self.get_system_printers())
        self.cmb_receipt_printer.setCurrentText(self.config.get("printer_name", ""))

        self.inp_invoice_path = QLineEdit(self.config.get("invoice_path", "./factures"))
        btn_browse_invoice = QPushButton("...")
        btn_browse_invoice.setFixedWidth(40)
        btn_browse_invoice.clicked.connect(self.browse_invoice_folder)
        
        h_invoice_lay = QHBoxLayout()
        h_invoice_lay.setContentsMargins(0, 0, 0, 0)
        h_invoice_lay.addWidget(self.inp_invoice_path)
        h_invoice_lay.addWidget(btn_browse_invoice)
        
        self.inp_header = QLineEdit(self.config.get("receipt_header", ""))
        self.inp_footer = QTextEdit(self.config.get("receipt_footer", ""))
        self.inp_footer.setMaximumHeight(50)
        
        form_print.addRow("Imprimante par défaut:", self.cmb_receipt_printer)
        form_print.addRow("Message d'accueil (Haut):", self.inp_header)
        form_print.addRow("Message de fin (Bas):", self.inp_footer)
        
        layout.addWidget(grp_print)

        # 🟢 إضافة قسم العيارات الافتراضية للذهب والفضة
        grp_metals = QGroupBox("Métaux par Défaut (Fonte / Coffre)")
        form_metals = QFormLayout(grp_metals)
        
        self.combo_default_gold = QComboBox()
        self.combo_default_silver = QComboBox()
        
        # إضافة القيم الثابتة كاحتياط
        self.combo_default_gold.addItem("Standard Or (730.0‰)", 730.0)
        self.combo_default_silver.addItem("Standard Argent (925.0‰)", 925.0)
        
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT name, purity_value FROM MetalTypes ORDER BY purity_value DESC")
                metals = cursor.fetchall()
                for m in metals:
                    val = float(m['purity_value'])
                    text = f"{m['name']} ({val}‰)"
                    self.combo_default_gold.addItem(text, val)
                    self.combo_default_silver.addItem(text, val)
        except Exception as e:
            print(f"Erreur chargement métaux: {e}")
            
        idx_gold = self.combo_default_gold.findData(float(self.config.get("default_gold_purity", 730.0)))
        if idx_gold >= 0: self.combo_default_gold.setCurrentIndex(idx_gold)
        
        idx_silver = self.combo_default_silver.findData(float(self.config.get("default_silver_purity", 925.0)))
        if idx_silver >= 0: self.combo_default_silver.setCurrentIndex(idx_silver)
        
        form_metals.addRow("Titre d'Or par défaut:", self.combo_default_gold)
        form_metals.addRow("Titre d'Argent par défaut:", self.combo_default_silver)
        
        layout.addWidget(grp_metals)
        
        btn = QPushButton("Enregistrer les paramètres")
        btn.setMinimumHeight(40)
        btn.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold;")
        btn.clicked.connect(self.save_config)
        layout.addWidget(btn)
        
        layout.addStretch()
        return widget

    def create_graphics_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        grp = QGroupBox("Zoom")
        h = QHBoxLayout(grp)
        self.slider_zoom = QSlider(Qt.Horizontal)
        self.slider_zoom.setRange(60, 180)
        self.slider_zoom.setValue(int(self.config.get("zoom_level", 100)))
        
        self.spin_zoom = QSpinBox()
        self.spin_zoom.setRange(60, 180)
        self.spin_zoom.setValue(int(self.config.get("zoom_level", 100)))
        
        self.slider_zoom.valueChanged.connect(self.spin_zoom.setValue)
        self.spin_zoom.valueChanged.connect(self.slider_zoom.setValue)
        
        btn_test = QPushButton("Appliquer")
        btn_test.clicked.connect(self.apply_graphics_live)
        
        h.addWidget(QLabel("Zoom:"))
        h.addWidget(self.slider_zoom)
        h.addWidget(self.spin_zoom)
        h.addWidget(btn_test)
        layout.addWidget(grp)
        
        btn = QPushButton("Enregistrer Affichage")
        btn.clicked.connect(self.save_config)
        layout.addWidget(btn)
        layout.addStretch()
        return widget

    def create_db_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        grp_backup = QGroupBox("Backup")
        h = QHBoxLayout(grp_backup)
        self.inp_backup = QLineEdit(self.config.get("backup_path", ""))
        btn_b = QPushButton("...")
        btn_b.clicked.connect(self.browse_backup_folder)
        btn_c = QPushButton("Créer")
        btn_c.clicked.connect(self.action_backup)
        h.addWidget(self.inp_backup)
        h.addWidget(btn_b)
        h.addWidget(btn_c)
        layout.addWidget(grp_backup)
        
        grp_danger = QGroupBox("Maintenance (Danger)")
        grp_danger.setStyleSheet("border: 1px solid red;")
        v = QVBoxLayout(grp_danger)
        btn_r = QPushButton("Restaurer")
        btn_r.clicked.connect(self.action_restore)
        btn_s = QPushButton("Données Démo")
        btn_s.clicked.connect(self.action_seed_db)
        
        btn_z = QPushButton(" ⚠️ Supprimer la Base de Données (Reset Total)")
        btn_z.setStyleSheet("background-color: #c0392b; color: white; font-weight: bold; padding: 10px;")
        btn_z.clicked.connect(self.action_reset_db)
        
        v.addWidget(btn_r)
        v.addWidget(btn_s)
        v.addWidget(btn_z)
        layout.addWidget(grp_danger)
        
        layout.addStretch()
        return widget

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self._update_dict_recursive(self.config, data)
            except: pass

    def _update_dict_recursive(self, d, u):
        for k, v in u.items():
            if isinstance(v, dict):
                d[k] = self._update_dict_recursive(d.get(k, {}), v)
            else:
                d[k] = v
        return d

    def save_config(self):
        self.config["shop_name"] = self.inp_shop_name.text()
        self.config["shop_address"] = self.inp_shop_address.text()
        self.config["shop_phone"] = self.inp_shop_phone.text()
        self.config["shop_rc"] = self.inp_shop_rc.text()
        self.config["shop_nif"] = self.inp_shop_nif.text()
        
        self.config["currency"] = self.inp_currency.text()
        self.config["printer_name"] = self.cmb_receipt_printer.currentText() 
        self.config["invoice_path"] = self.inp_invoice_path.text()
        self.config["receipt_header"] = self.inp_header.text()
        self.config["receipt_footer"] = self.inp_footer.toPlainText()
        
        self.config["zoom_level"] = self.spin_zoom.value()
        self.config["backup_path"] = self.inp_backup.text()

        # 🟢 حفظ العيارات المحددة
        self.config["default_gold_purity"] = self.combo_default_gold.currentData()
        self.config["default_silver_purity"] = self.combo_default_silver.currentData()

        self.tab_label_printer.update_config_dict()

        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)
            self.apply_graphics_live()
            QMessageBox.information(self, "Succès", "Les paramètres ont été enregistrés avec succès.")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur lors de la sauvegarde : {str(e)}")

    def apply_graphics_live(self):
        main_window = self.window()
        if hasattr(main_window, 'zoom_scale'):
            main_window.zoom_scale = self.spin_zoom.value() / 100.0
            main_window.refresh_ui_scaling()
            main_window.save_zoom_setting()

    def browse_backup_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier")
        if d: self.inp_backup.setText(d)

    def browse_invoice_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Sélectionner le dossier des factures")
        if d: self.inp_invoice_path.setText(d)

    def action_backup(self):
        if hasattr(self.manager.db, 'export_all_tables_to_csv_zip'):
            name = f"backup_{datetime.datetime.now().strftime('%Y%m%d')}.zip"
            path, _ = QFileDialog.getSaveFileName(self, "Save", name, "ZIP (*.zip)")
            if path: self.manager.db.export_all_tables_to_csv_zip(path)

    def action_restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open", "", "ZIP (*.zip)")
        if path and hasattr(self.manager.db, 'restore_from_archive_zip_destructive'):
            self.manager.db.restore_from_archive_zip_destructive(path)

    def action_seed_db(self):
        try:
            from database.data_seeder import DataSeeder
            DataSeeder().run()
            QMessageBox.information(self, "Ok", "Done.")
        except: pass

    def action_reset_db(self):
        reply = QMessageBox.critical(self, "Avertissement Critique",
                                     "Êtes-vous absolument sûr de vouloir supprimer TOUTES les données ?\n\n"
                                     "Cette action est irréversible et effacera l'historique complet du magasin.",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            password, ok = QInputDialog.getText(self, "Autorisation Requise",
                                                "Veuillez entrer le mot de passe administrateur pour confirmer le formatage :",
                                                QLineEdit.Password)
            if ok:
                if not password:
                    QMessageBox.warning(self, "Erreur", "Le mot de passe ne peut pas être vide.")
                    return
                
                if hasattr(self.manager.db, 'truncate_all_tables'):
                    success, msg = self.manager.db.truncate_all_tables(password)
                    if success:
                        QMessageBox.information(self, "Formatage Réussi", 
                                                "La base de données a été réinitialisée avec succès.\n"
                                                "L'application va maintenant se fermer pour appliquer les changements.")
                        sys.exit(0)
                    else:
                        QMessageBox.critical(self, "Échec de l'autorisation", msg)
                else:
                    QMessageBox.critical(self, "Erreur", "La fonction de réinitialisation n'est pas disponible dans le gestionnaire de base de données.")