# ui/widgets/settings/users_view.py

import json
import logging
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QCheckBox, QTreeWidget, QTreeWidgetItem,
    QSplitter, QLabel
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QBrush
import qtawesome as qta
from permissions_catalog import get_permission_tree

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
        self.btn_refresh.clicked.connect(self.refresh_view_data)
        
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
        filter_layout = QHBoxLayout()
        self.inp_perm_search = QLineEdit()
        self.inp_perm_search.setPlaceholderText("Rechercher une permission, un bouton, une action...")
        self.inp_perm_search.textChanged.connect(self.filter_permissions_tree)

        self.chk_auto_only = QCheckBox("Boutons/actions auto")
        self.chk_auto_only.stateChanged.connect(self.filter_permissions_tree)

        self.btn_expand_perms = QPushButton("Tout ouvrir")
        self.btn_expand_perms.clicked.connect(lambda: self.tree_perms.expandAll())
        self.btn_collapse_perms = QPushButton("Tout fermer")
        self.btn_collapse_perms.clicked.connect(lambda: self.tree_perms.collapseAll())

        filter_layout.addWidget(QLabel("Permissions:"))
        filter_layout.addWidget(self.inp_perm_search, stretch=1)
        filter_layout.addWidget(self.chk_auto_only)
        filter_layout.addWidget(self.btn_expand_perms)
        filter_layout.addWidget(self.btn_collapse_perms)
        r_layout.addLayout(filter_layout)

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
        """Build the recursive tree from the central permission catalog."""
        self.tree_perms.blockSignals(True)
        self.tree_perms.clear()
        
        header_font = QFont()
        header_font.setBold(True)
        header_font.setPointSize(10)

        for node in get_permission_tree():
            self._add_permission_node(self.tree_perms, node, header_font, depth=0)

        self.tree_perms.expandAll()
        if hasattr(self, "inp_perm_search"):
            self.filter_permissions_tree()
        self.tree_perms.blockSignals(False)

    def _add_permission_node(self, parent, node, header_font, depth=0):
        item = QTreeWidgetItem(parent)
        item.setText(0, node.get("label", node.get("key", "")))
        item.setData(0, Qt.UserRole, node.get("key"))
        item.setData(0, Qt.UserRole + 1, bool(node.get("auto")))
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
        item.setCheckState(0, Qt.Unchecked)

        icon_name = node.get("icon") or self._fallback_permission_icon(node.get("key"))
        icon_color = "#d4af37" if depth == 0 else "#7f8c8d"
        if icon_name:
            item.setIcon(0, qta.icon(icon_name, color=icon_color))

        if depth == 0:
            item.setFont(0, header_font)
            item.setForeground(0, QBrush(QColor("#2c3e50")))
            item.setBackground(0, QBrush(QColor("#f4f7fa")))

        for child_node in node.get("children", []):
            self._add_permission_node(item, child_node, header_font, depth + 1)
        return item

    def filter_permissions_tree(self):
        query = self.inp_perm_search.text().strip().lower()
        auto_only = self.chk_auto_only.isChecked()
        for i in range(self.tree_perms.topLevelItemCount()):
            item = self.tree_perms.topLevelItem(i)
            visible = self._filter_permission_item(item, query, auto_only)
            item.setHidden(not visible)

    def _filter_permission_item(self, item, query, auto_only):
        key = str(item.data(0, Qt.UserRole) or "").lower()
        text = item.text(0).lower()
        is_auto = bool(item.data(0, Qt.UserRole + 1))

        child_visible = False
        for i in range(item.childCount()):
            child = item.child(i)
            child_match = self._filter_permission_item(child, query, auto_only)
            child.setHidden(not child_match)
            child_visible = child_visible or child_match

        query_match = not query or query in text or query in key
        auto_match = not auto_only or is_auto or child_visible
        visible = (query_match and auto_match) or child_visible
        if visible and (query or auto_only):
            item.setExpanded(True)
        return visible

    @staticmethod
    def _fallback_permission_icon(key):
        if not key:
            return "fa5s.folder"
        if key.startswith("nav_"):
            return "fa5s.th-large"
        if key.startswith("tab_"):
            return "fa5s.folder"
        if key.startswith("act_"):
            return "fa5s.check-circle"
        if key.startswith("tool_"):
            return "fa5s.tools"
        return "fa5s.circle"

    def handle_item_changed(self, item, column):
        """Keep every level synchronized without Qt AutoTristate."""
        self.tree_perms.blockSignals(True)
        
        state = item.checkState(0)
        if item.childCount() > 0 and state != Qt.PartiallyChecked:
            self._set_children_state(item, state)
        
        self._refresh_parent_state(item.parent())
                    
        self.tree_perms.blockSignals(False)

    def _set_children_state(self, item, state):
        for i in range(item.childCount()):
            child = item.child(i)
            child.setCheckState(0, state)
            self._set_children_state(child, state)

    def _refresh_parent_state(self, parent):
        while parent:
            child_states = [
                parent.child(i).checkState(0)
                for i in range(parent.childCount())
            ]
            if all(state == Qt.Checked for state in child_states):
                parent.setCheckState(0, Qt.Checked)
            elif all(state == Qt.Unchecked for state in child_states):
                parent.setCheckState(0, Qt.Unchecked)
            else:
                parent.setCheckState(0, Qt.PartiallyChecked)
            parent = parent.parent()

    def get_selected_permissions(self):
        """Return selected permission keys from all tree depths."""
        selected = []
        for i in range(self.tree_perms.topLevelItemCount()):
            self._collect_checked_permissions(self.tree_perms.topLevelItem(i), selected)
        return json.dumps(selected)

    def _collect_checked_permissions(self, item, selected):
        key = item.data(0, Qt.UserRole)
        if key and item.checkState(0) != Qt.Unchecked:
            selected.append(key)
        for i in range(item.childCount()):
            self._collect_checked_permissions(item.child(i), selected)

    def set_permissions_from_json(self, json_str):
        """Apply a stored flat permission list to the recursive tree."""
        self.tree_perms.blockSignals(True)
        try:
            perms_list = json.loads(json_str) if json_str else []
            if isinstance(perms_list, str): 
                perms_list = json.loads(perms_list)
        except:
            perms_list = []

        perms_set = set(perms_list)
        for i in range(self.tree_perms.topLevelItemCount()):
            self._apply_permissions_to_item(self.tree_perms.topLevelItem(i), perms_set)

        self.tree_perms.blockSignals(False)

    def _apply_permissions_to_item(self, item, perms_set):
        key = item.data(0, Qt.UserRole)
        if item.childCount() == 0:
            item.setCheckState(0, Qt.Checked if key in perms_set else Qt.Unchecked)
            return item.checkState(0)

        child_states = [
            self._apply_permissions_to_item(item.child(i), perms_set)
            for i in range(item.childCount())
        ]
        key_selected = key and key in perms_set
        if all(state == Qt.Checked for state in child_states):
            item.setCheckState(0, Qt.Checked)
        elif key_selected or any(state != Qt.Unchecked for state in child_states):
            item.setCheckState(0, Qt.PartiallyChecked)
        elif all(state == Qt.Unchecked for state in child_states):
            item.setCheckState(0, Qt.Unchecked)
        else:
            item.setCheckState(0, Qt.PartiallyChecked)
        return item.checkState(0)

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

    def refresh_view_data(self):
        """Reload users and the permission tree, including auto-discovered buttons."""
        current_permissions = "[]"
        if self.current_edit_id:
            current_permissions = self.get_selected_permissions()

        self.build_permissions_tree()
        self.set_permissions_from_json(current_permissions)
        self.load_users()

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
