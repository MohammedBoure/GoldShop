# ui/widgets/settings/settings_tab.py

import os
import json
import shutil
import datetime
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
    QGroupBox, QFormLayout, QLineEdit, QTextEdit, QMessageBox, 
    QFileDialog, QTabWidget, QSpinBox, QCheckBox, QApplication,
    QComboBox, QSlider 
)
from PySide6.QtCore import Qt
import qtawesome as qta
from .users_view import UsersManagementView

CONFIG_FILE = "config.json"

class SettingsTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        # إعدادات افتراضية (تمت إضافة قسم Graphics)
        self.config = {
            "shop_name": "Bijouterie GoldShop",
            "receipt_header": "Bienvenue chez GoldShop",
            "receipt_footer": "Merci de votre visite !",
            "printer_name": "Microsoft Print to PDF",
            "currency": "DA",
            "backup_path": "./backups",
            # --- إعدادات الغرافيك الجديدة ---
            "theme": "Standard (Gold)",
            "zoom_level": 100,
            "animations": True
        }
        
        self.load_config()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # العنوان
        title = QLabel("Paramètres du Système")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #2c3e50; margin-bottom: 10px;")
        layout.addWidget(title)

        # التبويبات الفرعية للإعدادات
        self.tabs = QTabWidget()
        
        # 1. تبويب عام
        self.tab_general = self.create_general_tab()
        self.tabs.addTab(self.tab_general, "Général & Impression")

        # 2. تبويب الغرافيك (الجديد)
        self.tab_graphics = self.create_graphics_tab()
        self.tabs.addTab(self.tab_graphics, "Affichage & Graphismes")  # <--- تمت الإضافة
        
        # 3. تبويب قاعدة البيانات
        self.tab_db = self.create_db_tab()
        self.tabs.addTab(self.tab_db, "Base de Données")

        # 4. تبويب المستخدمين
        self.tab_users = UsersManagementView(self.manager)
        self.tabs.addTab(self.tab_users, "Utilisateurs & Rôles")
        
        layout.addWidget(self.tabs)

    # ============================================================
    # 1. تبويب الإعدادات العامة والطباعة
    # ============================================================
    def create_general_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # --- معلومات المحل ---
        grp_shop = QGroupBox("Informations du Magasin")
        form_shop = QFormLayout(grp_shop)
        
        self.inp_shop_name = QLineEdit(self.config["shop_name"])
        self.inp_currency = QLineEdit(self.config["currency"])
        
        form_shop.addRow("Nom de la Bijouterie:", self.inp_shop_name)
        form_shop.addRow("Devise (Symbole):", self.inp_currency)
        
        layout.addWidget(grp_shop)

        # --- إعدادات الطباعة (Tickets) ---
        grp_print = QGroupBox("Configuration des Tickets (Reçus)")
        form_print = QFormLayout(grp_print)
        
        self.inp_printer = QLineEdit(self.config["printer_name"])
        self.inp_printer.setPlaceholderText("Nom de l'imprimante système")
        
        self.inp_header = QLineEdit(self.config["receipt_header"])
        self.inp_header.setPlaceholderText("Texte en haut du ticket")
        
        self.inp_footer = QTextEdit()
        self.inp_footer.setPlainText(self.config["receipt_footer"])
        self.inp_footer.setMaximumHeight(60)
        
        form_print.addRow("Imprimante:", self.inp_printer)
        form_print.addRow("Entête (Header):", self.inp_header)
        form_print.addRow("Pied de page (Footer):", self.inp_footer)
        
        layout.addWidget(grp_print)
        
        # زر الحفظ
        btn_save = QPushButton("Enregistrer les Paramètres")
        btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        btn_save.setProperty("class", "btn_primary")
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.setFixedHeight(40)
        btn_save.clicked.connect(self.save_config)
        
        layout.addStretch()
        layout.addWidget(btn_save)
        
        return widget

    # ============================================================
    # 2. تبويب قاعدة البيانات (النسخ الاحتياطي + التوليد)
    # ============================================================
    def create_db_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        # --- النسخ الاحتياطي ---
        grp_backup = QGroupBox("Sauvegarde et Restauration")
        vbox_backup = QVBoxLayout(grp_backup)
        
        lbl_info = QLabel("Il est recommandé de faire une sauvegarde régulière de vos données.")
        lbl_info.setStyleSheet("color: #7f8c8d; font-style: italic;")
        vbox_backup.addWidget(lbl_info)
        
        hbox_actions = QHBoxLayout()
        
        btn_backup = QPushButton("Créer une Sauvegarde (Backup)")
        btn_backup.setIcon(qta.icon("fa5s.download", color="#2c3e50"))
        btn_backup.setFixedHeight(40)
        btn_backup.clicked.connect(self.action_backup)
        
        btn_restore = QPushButton("Restaurer une Sauvegarde")
        btn_restore.setIcon(qta.icon("fa5s.upload", color="#2c3e50"))
        btn_restore.setFixedHeight(40)
        btn_restore.clicked.connect(self.action_restore)
        
        hbox_actions.addWidget(btn_backup)
        hbox_actions.addWidget(btn_restore)
        
        vbox_backup.addLayout(hbox_actions)
        layout.addWidget(grp_backup)
        
        # --- منطقة الخطر (Danger Zone) ---
        grp_danger = QGroupBox("Zone de Danger & Développement")
        grp_danger.setStyleSheet("QGroupBox { border: 1px solid #e74c3c; } QGroupBox::title { color: #e74c3c; }")
        vbox_danger = QVBoxLayout(grp_danger)
        
        lbl_danger = QLabel("Attention: Ces actions sont irréversibles.")
        lbl_danger.setStyleSheet("color: #e74c3c; font-weight: bold;")
        vbox_danger.addWidget(lbl_danger)
        
        # زر إنشاء البيانات العشوائية (الجديد)
        btn_seed = QPushButton("Générer Données Démo (1 an d'activité)")
        btn_seed.setIcon(qta.icon("fa5s.magic", color="#e67e22"))
        btn_seed.setToolTip("Efface tout et génère des données de test")
        btn_seed.setStyleSheet("background-color: #fdf2e9; color: #d35400; border: 1px solid #e67e22;")
        btn_seed.setFixedHeight(40)
        btn_seed.clicked.connect(self.action_seed_db)
        vbox_danger.addWidget(btn_seed)

        # زر الفورمات
        btn_reset = QPushButton("Réinitialiser la Base de Données (Formatage)")
        btn_reset.setIcon(qta.icon("fa5s.bomb", color="#c0392b"))
        btn_reset.setStyleSheet("background-color: #fadbd8; color: #c0392b; border: 1px solid #c0392b;")
        btn_reset.setFixedHeight(40)
        btn_reset.clicked.connect(self.action_reset_db)
        
        vbox_danger.addWidget(btn_reset)
        layout.addWidget(grp_danger)
        
        layout.addStretch()
        
        return widget

    # ============================================================
    # المنطق (Logic)
    # ============================================================

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    saved_config = json.load(f)
                    self.config.update(saved_config)
            except Exception as e:
                print(f"Erreur chargement config: {e}")

    def apply_graphics_live(self):
        """تطبيق إعدادات الغرافيك فوراً على النافذة الرئيسية"""
        # الحصول على النافذة الرئيسية (MainWindow)
        main_window = self.window()
        
        # 1. تطبيق الزووم
        if hasattr(main_window, 'change_zoom'):
            # نحول القيمة من 100 إلى 1.0، ومن 120 إلى 1.2 وهكذا
            # لكن دالة change_zoom التي كتبناها سابقاً كانت تعتمد على delta (+0.1)
            # لذا سنعدل قيمة self.zoom_scale مباشرة في الـ MainWindow ثم نستدعي التحديث
            
            target_scale = self.spin_zoom.value() / 100.0
            main_window.zoom_scale = target_scale
            main_window.refresh_ui_scaling() # الدالة التي أنشأناها في الخطوة السابقة
            
        # 2. تطبيق الأنيمشن (يمكن استخدام هذه القيمة في MainWindow)
        if hasattr(main_window, 'animations_enabled'):
            main_window.animations_enabled = self.chk_anim.isChecked()

    def save_config(self):
        # 1. حفظ القيم القديمة
        self.config["shop_name"] = self.inp_shop_name.text()
        self.config["currency"] = self.inp_currency.text()
        self.config["printer_name"] = self.inp_printer.text()
        self.config["receipt_header"] = self.inp_header.text()
        self.config["receipt_footer"] = self.inp_footer.toPlainText()
        
        # 2. حفظ قيم الغرافيك الجديدة
        self.config["theme"] = self.cb_theme.currentText()
        self.config["zoom_level"] = self.spin_zoom.value()
        self.config["animations"] = self.chk_anim.isChecked()
        
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)
            
            # تطبيق التغييرات فوراً
            self.apply_graphics_live()
            
            QMessageBox.information(self, "Succès", "Paramètres enregistrés avec succès.")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'enregistrer: {e}")

    def action_backup(self):
        default_name = f"backup_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
        path, _ = QFileDialog.getSaveFileName(self, "Sauvegarder la base", default_name, "Fichiers ZIP (*.zip)")
        
        if path:
            try:
                if hasattr(self.manager.db, 'export_all_tables_to_csv_zip'):
                    success, msg = self.manager.db.export_all_tables_to_csv_zip(path)
                    if success:
                        QMessageBox.information(self, "Succès", f"Sauvegarde créée:\n{path}")
                    else:
                        QMessageBox.critical(self, "Erreur", f"Échec de la sauvegarde:\n{msg}")
                else:
                    QMessageBox.warning(self, "Non supporté", "La fonction de sauvegarde n'est pas configurée.")
            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Erreur inattendue: {e}")

    def action_restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Sélectionner une sauvegarde", "", "Fichiers ZIP (*.zip)")
        
        if path:
            confirm = QMessageBox.warning(
                self, "Attention", 
                "La restauration va écraser toutes les données actuelles !\nÊtes-vous sûr de vouloir continuer ?",
                QMessageBox.Yes | QMessageBox.No
            )
            
            if confirm == QMessageBox.Yes:
                try:
                    if hasattr(self.manager.db, 'restore_from_archive_zip_destructive'):
                        success, msg = self.manager.db.restore_from_archive_zip_destructive(path)
                        if success:
                            QMessageBox.information(self, "Succès", "Données restaurées avec succès.\nVeuillez redémarrer l'application.")
                        else:
                            QMessageBox.critical(self, "Erreur", f"Échec de la restauration:\n{msg}")
                    else:
                        QMessageBox.warning(self, "Non supporté", "La fonction de restauration n'est pas configurée.")
                except Exception as e:
                    QMessageBox.critical(self, "Erreur", f"Erreur inattendue: {e}")

    def action_reset_db(self):
        text, ok = QLineEdit.getText(None, "Confirmation de Sécurité", "Tapez 'CONFIRMER' pour effacer toutes les données :")
        if ok and text == "CONFIRMER":
            try:
                tables = ["Inventory", "Sales", "SaleItems", "ClientPayments", "SupplierTransactions", "Expenses", "CashBox", "Repairs", "ProductHistory"]
                
                with self.manager.db.get_db_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
                    for tbl in tables:
                        cursor.execute(f"TRUNCATE TABLE {tbl}")
                    cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
                    conn.commit()
                
                QMessageBox.information(self, "Réinitialisé", "La base de données a été vidée.")
            except Exception as e:
                QMessageBox.critical(self, "Erreur", f"Erreur lors de la réinitialisation: {e}")

    # --- دالة التوليد الجديدة ---
    def action_seed_db(self):
        """تشغيل سكربت توليد البيانات"""
        confirm = QMessageBox.question(
            self, "Génération de données", 
            "⚠️ ATTENTION : Cette opération va SUPPRIMER toutes les données existantes \n"
            "et générer des données fictives pour tester l'application.\n\n"
            "Voulez-vous vraiment continuer ?",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if confirm == QMessageBox.Yes:
            try:
                # استيراد السكربت ديناميكياً لتجنب مشاكل الاستيراد عند بدء التشغيل
                from database.data_seeder import DataSeeder
                
                # تغيير مؤشر الماوس للانتظار
                QApplication.setOverrideCursor(Qt.WaitCursor)
                
                seeder = DataSeeder()
                seeder.run()
                
                QApplication.restoreOverrideCursor()
                QMessageBox.information(self, "Succès", "Données de test générées avec succès !\nVous pouvez maintenant explorer les tableaux de bord.")
                
            except ImportError:
                QApplication.restoreOverrideCursor()
                QMessageBox.critical(self, "Erreur", "Le fichier 'database/data_seeder.py' est introuvable.")
            except Exception as e:
                QApplication.restoreOverrideCursor()
                QMessageBox.critical(self, "Erreur", f"Une erreur est survenue pendant la génération :\n{e}")


    def create_graphics_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        # --- قسم القياس والزووم (Zoom & Scaling) ---
        grp_scale = QGroupBox("Échelle de l'interface (Zoom)")
        vbox_scale = QVBoxLayout(grp_scale)

        lbl_desc = QLabel("Ajustez la taille globale de l'interface pour les écrans haute résolution.")
        lbl_desc.setStyleSheet("color: #7f8c8d;")
        vbox_scale.addWidget(lbl_desc)

        hbox_zoom = QHBoxLayout()
        
        # Slider
        self.slider_zoom = QSlider(Qt.Horizontal)
        self.slider_zoom.setMinimum(60)  # 60%
        self.slider_zoom.setMaximum(180) # 180%
        self.slider_zoom.setValue(int(self.config.get("zoom_level", 100)))
        self.slider_zoom.setTickPosition(QSlider.TicksBelow)
        self.slider_zoom.setTickInterval(10)

        # SpinBox (لعرض القيمة رقمياً)
        self.spin_zoom = QSpinBox()
        self.spin_zoom.setRange(60, 180)
        self.spin_zoom.setSuffix("%")
        self.spin_zoom.setValue(int(self.config.get("zoom_level", 100)))
        self.spin_zoom.setFixedWidth(80)

        # ربط الـ Slider بـ SpinBox والعكس
        self.slider_zoom.valueChanged.connect(self.spin_zoom.setValue)
        self.spin_zoom.valueChanged.connect(self.slider_zoom.setValue)
        
        # زر تطبيق تجريبي فوري
        btn_apply_zoom = QPushButton("Test")
        btn_apply_zoom.setFixedWidth(60)
        btn_apply_zoom.clicked.connect(self.apply_graphics_live)

        hbox_zoom.addWidget(QLabel("Niveau de Zoom:"))
        hbox_zoom.addWidget(self.slider_zoom)
        hbox_zoom.addWidget(self.spin_zoom)
        hbox_zoom.addWidget(btn_apply_zoom)

        vbox_scale.addLayout(hbox_zoom)
        layout.addWidget(grp_scale)

        # زر الحفظ (مكرر في الأسفل لتسهيل الوصول)
        btn_save = QPushButton("Enregistrer les Paramètres")
        btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        btn_save.setProperty("class", "btn_primary")
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.setFixedHeight(40)
        btn_save.clicked.connect(self.save_config)

        layout.addStretch()
        layout.addWidget(btn_save)

        return widget