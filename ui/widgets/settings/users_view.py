# ui/widgets/settings/users_view.py

import json
import logging
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QCheckBox, QTreeWidget, QTreeWidgetItem,
    QSplitter
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QBrush
import qtawesome as qta

# ===========================================================
# شجرة الصلاحيات الشاملة 
# ===========================================================
SYSTEM_PERMISSIONS = {
    "1. MENU_SIDEBAR": {
        "label": "Menu latéral (interfaces principales)",
        "icon": "fa5s.bars",
        "perms": {
            "nav_dashboard": "Tableau de bord (Dashboard)",
            "nav_inventory": "Stock et produits",
            "nav_sales": "Point de vente (POS)",
            "nav_versement": "Versements & Dettes",
            "nav_partners": "Partenaires et clients",
            "nav_services": "Atelier et services",
            "nav_finance": "Finance et caisse",
            "nav_reports": "Rapports",
            "nav_history": "Historique et traçabilité",
            "nav_data": "Données de base",
            "nav_settings": "Paramètres et utilisateurs",
        }
    },
    "1_2. TOOLS_ACCESS": {
        "label": "Accès aux Outils Rapides",
        "icon": "fa5s.tools",
        "perms": {
            "tool_calculator": "Calculatrice Or",
            "tool_audit": "Contrôle Caisse",
            "tool_zakat": "Calculateur Zakat",
            "tool_market_prices": "Marché (Devises)"
        }
    },
    "1_5. INVENTORY_TABS": {
        "label": "Onglets du stock",
        "icon": "fa5s.boxes",
        "perms": {
            "tab_inv_list": "Liste du stock (affichage et recherche)",
            "tab_inv_form": "Ajouter des produits"
        }
    },
    "2. PARTNERS_TABS": {
        "label": "Onglets des partenaires",
        "icon": "fa5s.users",
        "perms": {
            "tab_clients": "Gestion des clients",
            "tab_suppliers": "Gestion des fournisseurs et artisans"
        }
    },
    "3. SERVICES_TABS": {
        "label": "Onglets de l’atelier",
        "icon": "fa5s.tools",
        "perms": {
            "tab_repairs": "Gestion des réparations",
            "tab_artisans": "Comptes des artisans"
        }
    },
    "4. FINANCE_TABS": {
        "label": "Onglets financiers",
        "icon": "fa5s.wallet",
        "perms": {
            "finance_view": "Résumé financier général",
            "tab_treasury_ops": "Opérations Rapides (Caisses/Coffres)",
            "tab_cashbox": "Registre de caisse",
            "tab_expenses": "Gestion des dépenses"
        }
    },
    "5. DATA_TABS": {
        "label": "Onglets des données de base",
        "icon": "fa5s.database",
        "perms": {
            "tab_metals": "Types de métaux",
            "tab_categories": "Catégories de produits",
            "tab_product_names": "Désignations (Noms des produits)",
            "tab_invoice_notes": "Notes de facture (الشروط والملاحظات)", 
            "tab_locations": "Emplacements de stockage",
            "tab_currencies": "Devises",
            "tab_treasury_locs": "Coffres et caisses",
            "tab_exp_cats": "Catégories de dépenses"
        }
    },
    "6. HISTORY_TABS": {
        "label": "Onglets d’historique",
        "icon": "fa5s.history",
        "perms": {
            "tab_hist_sessions": "Historique des sessions",
            "tab_hist_sales": "Historique des ventes",
            "tab_hist_products": "Tableau des Réalisations (Événements)"
        }
    },
    "7. SETTINGS_TABS": {
        "label": "Onglets des paramètres",
        "icon": "fa5s.cogs",
        "perms": {
            "tab_config": "Paramètres généraux du système",
            "tab_users": "Gestion des permissions et des utilisateurs",
            "tab_system_logs":"Logs"
        }
    },
    "8. SENSITIVE_ACTIONS": {
        "label": "Actions sensibles",
        "icon": "fa5s.user-shield",
        "perms": {
            "act_sale_correction": "Correction avancÃ©e des ventes depuis Versement"
        }
    }
}

class UsersManagementView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.current_edit_id = None
        self.init_ui()

    def init_ui(self):
        main_layout = QHBoxLayout(self)
        splitter = QSplitter(Qt.Horizontal)
        
        # --- اللوحة اليسرى ---
        left_widget = QWidget()
        l_layout = QVBoxLayout(left_widget)
        
        btn_lay = QHBoxLayout()
        self.btn_refresh = QPushButton("Actualiser")
        self.btn_refresh.setIcon(qta.icon("fa5s.sync"))
        self.btn_refresh.clicked.connect(self.load_users)
        
        self.btn_delete = QPushButton("Supprimer")
        self.btn_delete.setIcon(qta.icon("fa5s.trash"))
        self.btn_delete.setStyleSheet("color: #c0392b; font-weight: bold;")
        self.btn_delete.clicked.connect(self.delete_user)
        
        btn_lay.addWidget(self.btn_refresh)
        btn_lay.addWidget(self.btn_delete)
        
        self.table = QTableWidget()
        self.table.setColumnCount(2)
        self.table.setHorizontalHeaderLabels(["Utilisateur", "Rôle"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.clicked.connect(self.on_table_click)
        
        l_layout.addLayout(btn_lay)
        l_layout.addWidget(self.table)
        splitter.addWidget(left_widget)

        # --- اللوحة اليمنى ---
        right_widget = QWidget()
        r_layout = QVBoxLayout(right_widget)
        
        form_box = QGroupBox("Détails de l'utilisateur")
        form = QFormLayout(form_box)
        self.inp_username = QLineEdit()
        self.inp_fullname = QLineEdit()
        self.inp_password = QLineEdit()
        self.inp_password.setEchoMode(QLineEdit.Password)
        self.inp_password.setPlaceholderText("Laisser vide pour garder l'ancien")
        
        self.combo_role = QComboBox()
        self.combo_role.addItems(["Sales", "Manager", "Admin", "Artisan"])
        
        self.chk_active = QCheckBox("Compte Actif")
        self.chk_active.setChecked(True)
        
        form.addRow("Nom d'utilisateur:", self.inp_username)
        form.addRow("Nom complet:", self.inp_fullname)
        form.addRow("Mot de passe:", self.inp_password)
        form.addRow("Rôle:", self.combo_role)
        form.addRow("", self.chk_active)
        r_layout.addWidget(form_box)
        
        # شجرة الصلاحيات
        self.tree_perms = QTreeWidget()
        self.tree_perms.setHeaderLabel("Accès aux Interfaces (Cochez pour autoriser)")
        self.tree_perms.itemChanged.connect(self.handle_item_changed) # ربط المنطق اليدوي
        self.build_permissions_tree()
        r_layout.addWidget(self.tree_perms)
        
        # أزرار الحفظ
        h_btns = QHBoxLayout()
        self.btn_cancel = QPushButton("Nouveau")
        self.btn_cancel.setIcon(qta.icon("fa5s.plus"))
        self.btn_cancel.clicked.connect(self.clear_form)
        
        self.btn_save = QPushButton("Enregistrer")
        self.btn_save.setIcon(qta.icon("fa5s.save"))
        self.btn_save.setStyleSheet("background-color: #007572; color: white; padding: 6px; font-weight: bold;")
        self.btn_save.clicked.connect(self.save_user)
        
        h_btns.addWidget(self.btn_cancel)
        h_btns.addWidget(self.btn_save)
        r_layout.addLayout(h_btns)
        
        splitter.addWidget(right_widget)
        splitter.setStretchFactor(1, 2)
        main_layout.addWidget(splitter)
        
        self.load_users()

    def build_permissions_tree(self):
        """بناء الشجرة باستخدام منطق يدوي صارم لتجنب أخطاء PySide6"""
        self.tree_perms.blockSignals(True)
        self.tree_perms.clear()
        
        header_font = QFont()
        header_font.setBold(True)
        header_font.setPointSize(10)

        for group_id, content in sorted(SYSTEM_PERMISSIONS.items()):
            group_item = QTreeWidgetItem(self.tree_perms)
            group_item.setText(0, content["label"])
            group_item.setIcon(0, qta.icon(content["icon"], color="#d4af37"))
            
            # إزالة AutoTristate تماماً
            group_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            group_item.setCheckState(0, Qt.Unchecked)
            
            group_item.setFont(0, header_font)
            group_item.setForeground(0, QBrush(QColor("#2c3e50")))
            group_item.setBackground(0, QBrush(QColor("#f4f7fa")))

            if "perms" in content:
                for key, label in content["perms"].items():
                    child = QTreeWidgetItem(group_item)
                    child.setText(0, label)
                    child.setData(0, Qt.UserRole, key)
                    child.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                    child.setCheckState(0, Qt.Unchecked)
                    
                    if key.startswith("nav_"): icon = "fa5s.th-large"
                    elif key.startswith("tab_"): icon = "fa5s.folder"
                    elif key == "finance_view": icon = "fa5s.chart-bar"
                    else: icon = "fa5s.check-circle"
                    child.setIcon(0, qta.icon(icon, color="#7f8c8d"))

        self.tree_perms.expandAll()
        self.tree_perms.blockSignals(False)

    def handle_item_changed(self, item, column):
        """منطق يدوي قوي لربط الآباء بالأبناء لتفادي ثغرات الواجهة"""
        self.tree_perms.blockSignals(True)
        
        # إذا كان العنصر "أب" (مجموعة)
        if item.childCount() > 0:
            state = item.checkState(0)
            for i in range(item.childCount()):
                item.child(i).setCheckState(0, state)
        
        # إذا كان العنصر "ابن" (تبويب)
        else:
            parent = item.parent()
            if parent:
                checked_count = sum(1 for i in range(parent.childCount()) if parent.child(i).checkState(0) == Qt.Checked)
                if checked_count == 0:
                    parent.setCheckState(0, Qt.Unchecked)
                elif checked_count == parent.childCount():
                    parent.setCheckState(0, Qt.Checked)
                else:
                    parent.setCheckState(0, Qt.PartiallyChecked)
                    
        self.tree_perms.blockSignals(False)

    def get_selected_permissions(self):
        """جلب المفاتيح من الأبناء فقط بدقة"""
        selected = []
        for i in range(self.tree_perms.topLevelItemCount()):
            group = self.tree_perms.topLevelItem(i)
            for j in range(group.childCount()):
                child = group.child(j)
                if child.checkState(0) == Qt.Checked:
                    key = child.data(0, Qt.UserRole)
                    if key: selected.append(key)
        return json.dumps(selected)

    def set_permissions_from_json(self, json_str):
        """إسقاط البيانات المحفوظة على الشجرة بأمان تام"""
        self.tree_perms.blockSignals(True) # منع الإشارات أثناء التحميل لتفادي التداخل
        try:
            perms_list = json.loads(json_str) if json_str else []
            if isinstance(perms_list, str): 
                perms_list = json.loads(perms_list)
        except:
            perms_list = []

        for i in range(self.tree_perms.topLevelItemCount()):
            group = self.tree_perms.topLevelItem(i)
            checked_children = 0
            
            # تحديد الأبناء
            for j in range(group.childCount()):
                child = group.child(j)
                key = child.data(0, Qt.UserRole)
                if key and key in perms_list:
                    child.setCheckState(0, Qt.Checked)
                    checked_children += 1
                else:
                    child.setCheckState(0, Qt.Unchecked)
            
            # تحديد الأب بناءً على أبنائه
            if checked_children == 0:
                group.setCheckState(0, Qt.Unchecked)
            elif checked_children == group.childCount():
                group.setCheckState(0, Qt.Checked)
            else:
                group.setCheckState(0, Qt.PartiallyChecked)

        self.tree_perms.blockSignals(False)

    def load_users(self):
        self.table.setRowCount(0)
        try:
            users = self.manager.users.get_all_users()
            for r, u in enumerate(users):
                self.table.insertRow(r)
                
                item_username = QTableWidgetItem(u['username'])
                item_username.setData(Qt.UserRole, u) 
                
                self.table.setItem(r, 0, item_username)
                self.table.setItem(r, 1, QTableWidgetItem(u['role']))
        except Exception as e:
            logging.error(f"Error loading users: {e}")

    def on_table_click(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        self.current_edit_id = data['id']
        self.inp_username.setText(data['username'])
        self.inp_fullname.setText(data.get('full_name', ''))
        self.combo_role.setCurrentText(data['role'])
        self.chk_active.setChecked(bool(data['is_active']))
        self.set_permissions_from_json(data.get('permissions', '[]'))
        self.btn_save.setText("Modifier l'utilisateur")

    def save_user(self):
        username = self.inp_username.text().strip()
        if not username: return
        
        perms = self.get_selected_permissions()
        
        try:
            if self.current_edit_id:
                self.manager.users.update_user(self.current_edit_id, self.inp_fullname.text(), 
                                               self.combo_role.currentText(), self.chk_active.isChecked())
                self.manager.users.update_permissions(self.current_edit_id, perms)
                if self.inp_password.text():
                    self.manager.users.change_password(self.current_edit_id, self.inp_password.text())
            else:
                if not self.inp_password.text():
                    QMessageBox.warning(self, "Erreur", "Le mot de passe est obligatoire pour un nouveau compte.")
                    return
                self.manager.users.add_user(username, self.inp_password.text(), self.inp_fullname.text(), 
                                            self.combo_role.currentText(), permissions=perms)
            
            self.load_users()
            self.clear_form()
        except Exception as e:
            QMessageBox.critical(self, "Erreur", str(e))

    def delete_user(self):
        if not self.current_edit_id: return
        if QMessageBox.question(self, "Confirmation", "Voulez-vous supprimer cet utilisateur ?") == QMessageBox.Yes:
            self.manager.users.delete_user(self.current_edit_id)
            self.load_users()
            self.clear_form()

    def clear_form(self):
        self.current_edit_id = None
        self.inp_username.clear()
        self.inp_fullname.clear()
        self.inp_password.clear()
        self.set_permissions_from_json("[]")
        self.btn_save.setText("Enregistrer")
