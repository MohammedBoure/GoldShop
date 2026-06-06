# ui/widgets/settings/users_view.py

import json
import logging
import unicodedata

import qtawesome as qta
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from permissions_catalog import get_auto_permissions_registry_path, get_permission_tree
from ui.deferred_loading import defer_initial_load
from permission_profiles import (
    delete_permission_profile,
    load_permission_profiles,
    resolve_profile_permissions,
    save_permission_profile,
)
from ui.dialog_theme import apply_dialog_theme
from ui.dialogs.touch_dialog import TouchDialogMixin
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
    touch_button_stylesheet,
    touch_input_stylesheet,
    touch_table_stylesheet,
)


def _fold_search_text(value):
    return (
        unicodedata.normalize("NFKD", str(value or ""))
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )


class PermissionProfileDialog(TouchDialogMixin, QDialog):
    def __init__(self, parent=None, name="", description=""):
        super().__init__(parent)
        apply_dialog_theme(self, parent, "permissionProfileDialog")
        self.setWindowTitle("Profil de permissions")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.inp_name = QLineEdit(name)
        self.inp_name.setPlaceholderText("Ex: Responsable caisse")
        self.inp_name.textEdited.connect(self.mark_dirty)
        apply_touch_input_defaults(self.inp_name)
        self.inp_description = QTextEdit(description)
        self.inp_description.setPlaceholderText("Role du profil, limites et contexte d'utilisation")
        self.inp_description.setFixedHeight(90)
        self.inp_description.textChanged.connect(self.mark_dirty)
        apply_touch_input_defaults(self.inp_description)
        form.addRow("Nom", self.inp_name)
        form.addRow("Description", self.inp_description)
        layout.addLayout(form)

        keyboard_button = self.add_keyboard_button(text="Clavier", target=self.inp_name)
        footer, _buttons = self.create_touch_footer(
            primary_text="Enregistrer",
            cancel_text="Annuler",
            primary_slot=self.accept,
            extra_buttons=(keyboard_button,),
        )
        layout.addLayout(footer)
        self.setup_touch_dialog(size="compact", dirty_tracking=True)
        self.inp_name.setFocus(Qt.OtherFocusReason)

    def get_data(self):
        return (
            self.inp_name.text().strip(),
            self.inp_description.toPlainText().strip(),
        )


class PermissionsTreeDialog(TouchDialogMixin, QDialog):
    def __init__(self, parent=None, permissions_json="[]", search_text="", auto_only=False):
        super().__init__(parent)
        apply_dialog_theme(self, parent, "permissionsTreeDialog")
        self.setWindowTitle("Vue large des permissions")
        self.setMinimumSize(900, 600)
        self.resize(1180, 760)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        title = QLabel("Permissions utilisateur")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)

        toolbar = QHBoxLayout()
        self.inp_perm_search = QLineEdit()
        self.inp_perm_search.setPlaceholderText("Rechercher permission ou Cle technique...")
        self.inp_perm_search.setClearButtonEnabled(True)
        self.inp_perm_search.textChanged.connect(self.filter_permissions_tree)
        apply_touch_input_defaults(self.inp_perm_search)
        self.chk_auto_only = QCheckBox("Auto seulement")
        self.chk_auto_only.stateChanged.connect(self.filter_permissions_tree)
        self.lbl_perm_count = QLabel("0 selection")
        self.lbl_perm_count.setObjectName("countPill")
        self.btn_search_keyboard = self._make_button("Clavier", "fa5s.keyboard")
        self.btn_search_keyboard.clicked.connect(lambda: self.show_virtual_keyboard(self.inp_perm_search))
        toolbar.addWidget(self.inp_perm_search, 1)
        toolbar.addWidget(self.btn_search_keyboard)
        toolbar.addWidget(self.chk_auto_only)
        toolbar.addWidget(self.lbl_perm_count)
        layout.addLayout(toolbar)

        actions = QHBoxLayout()
        self.btn_expand = self._make_button("Tout ouvrir", "fa5s.expand-alt")
        self.btn_expand.clicked.connect(lambda: self.tree_perms.expandAll())
        self.btn_collapse = self._make_button("Tout fermer", "fa5s.compress-alt")
        self.btn_collapse.clicked.connect(lambda: self.tree_perms.collapseAll())
        self.btn_check_all = self._make_button("Tout autoriser", "fa5s.check-double")
        self.btn_check_all.clicked.connect(lambda: self.set_all_permissions_state(Qt.Checked))
        self.btn_uncheck_all = self._make_button("Tout retirer", "fa5s.times")
        self.btn_uncheck_all.clicked.connect(lambda: self.set_all_permissions_state(Qt.Unchecked))
        actions.addWidget(self.btn_expand)
        actions.addWidget(self.btn_collapse)
        actions.addStretch()
        actions.addWidget(self.btn_check_all)
        actions.addWidget(self.btn_uncheck_all)
        layout.addLayout(actions)

        self.tree_perms = QTreeWidget()
        self.tree_perms.setColumnCount(2)
        self.tree_perms.setHeaderLabels(["Permission", "Cle technique"])
        self.tree_perms.setAlternatingRowColors(True)
        self.tree_perms.setUniformRowHeights(True)
        self.tree_perms.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree_perms.header().setSectionResizeMode(1, QHeaderView.Interactive)
        self.tree_perms.setColumnWidth(1, 420)
        self.tree_perms.itemChanged.connect(self.handle_item_changed)
        apply_touch_table_defaults(self.tree_perms)
        layout.addWidget(self.tree_perms, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Appliquer")
        buttons.button(QDialogButtonBox.Cancel).setText("Annuler")
        apply_touch_button_defaults(buttons.button(QDialogButtonBox.Ok), primary=True)
        apply_touch_button_defaults(buttons.button(QDialogButtonBox.Cancel))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.build_permissions_tree()
        self.set_permissions_from_json(permissions_json)
        self.inp_perm_search.setText(search_text)
        self.chk_auto_only.setChecked(auto_only)
        self.filter_permissions_tree()
        self.setup_touch_dialog(size="fullscreen")
        self.inp_perm_search.setFocus(Qt.OtherFocusReason)

    def _make_button(self, text, icon_name=None):
        button = QPushButton(text)
        if icon_name:
            icon = qta.icon(icon_name, color="#34495e")
            if icon is not None:
                button.setIcon(icon)
        apply_touch_button_defaults(button)
        return button

    def build_permissions_tree(self):
        self.tree_perms.blockSignals(True)
        self.tree_perms.clear()
        header_font = QFont()
        header_font.setBold(True)
        header_font.setPointSize(10)
        for node in get_permission_tree():
            self._add_permission_node(self.tree_perms, node, header_font, depth=0)
        self.tree_perms.expandToDepth(2)
        self.tree_perms.blockSignals(False)

    def _add_permission_node(self, parent, node, header_font, depth=0):
        item = QTreeWidgetItem(parent)
        key = node.get("key")
        label = node.get("label", key or node.get("id", ""))
        item.setText(0, label)
        item.setText(1, key or "")
        item.setData(0, Qt.UserRole, key)
        item.setData(0, Qt.UserRole + 1, bool(node.get("auto")))
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
        item.setCheckState(0, Qt.Unchecked)
        if key:
            item.setToolTip(0, f"{label}\n\nCle technique: {key}")
            item.setToolTip(1, key)

        icon_name = node.get("icon") or UsersManagementView._fallback_permission_icon(key)
        icon_color = "#007572" if depth == 0 else "#6b7280"
        if icon_name:
            icon = qta.icon(icon_name, color=icon_color)
            if icon is not None:
                item.setIcon(0, icon)

        if depth == 0:
            item.setFont(0, header_font)
            item.setForeground(0, QBrush(QColor("#17202a")))
            item.setBackground(0, QBrush(QColor("#eef3f7")))
        if bool(node.get("auto")):
            item.setForeground(0, QBrush(QColor("#275f8f")))
            item.setForeground(1, QBrush(QColor("#6b7280")))
        else:
            item.setForeground(1, QBrush(QColor("#7b8794")))

        for child_node in node.get("children", []):
            self._add_permission_node(item, child_node, header_font, depth + 1)
        return item

    def handle_item_changed(self, item, column):
        if column != 0:
            return
        self.tree_perms.blockSignals(True)
        state = item.checkState(0)
        if item.childCount() > 0 and state != Qt.PartiallyChecked:
            self._set_children_state(item, state)
        self._refresh_parent_state(item.parent())
        self.tree_perms.blockSignals(False)
        self.update_permission_count()

    def _set_children_state(self, item, state):
        for i in range(item.childCount()):
            child = item.child(i)
            child.setCheckState(0, state)
            self._set_children_state(child, state)

    def _refresh_parent_state(self, parent):
        while parent:
            child_states = [parent.child(i).checkState(0) for i in range(parent.childCount())]
            if child_states and all(state == Qt.Checked for state in child_states):
                parent.setCheckState(0, Qt.Checked)
            elif child_states and all(state == Qt.Unchecked for state in child_states):
                parent.setCheckState(0, Qt.Unchecked)
            else:
                parent.setCheckState(0, Qt.PartiallyChecked)
            parent = parent.parent()

    def set_all_permissions_state(self, state):
        self.tree_perms.blockSignals(True)
        for i in range(self.tree_perms.topLevelItemCount()):
            item = self.tree_perms.topLevelItem(i)
            item.setCheckState(0, state)
            self._set_children_state(item, state)
        self.tree_perms.blockSignals(False)
        self.update_permission_count()

    def get_selected_permissions(self):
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
        self.tree_perms.blockSignals(True)
        try:
            perms_list = json.loads(json_str) if json_str else []
            if isinstance(perms_list, str):
                perms_list = json.loads(perms_list)
        except Exception:
            perms_list = []
        perms_set = set(perms_list if isinstance(perms_list, list) else [])
        for i in range(self.tree_perms.topLevelItemCount()):
            self._apply_permissions_to_item(self.tree_perms.topLevelItem(i), perms_set)
        self.tree_perms.blockSignals(False)
        self.update_permission_count()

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
        if child_states and all(state == Qt.Checked for state in child_states):
            item.setCheckState(0, Qt.Checked)
        elif key_selected or any(state != Qt.Unchecked for state in child_states):
            item.setCheckState(0, Qt.PartiallyChecked)
        else:
            item.setCheckState(0, Qt.Unchecked)
        return item.checkState(0)

    def update_permission_count(self):
        selected = len(json.loads(self.get_selected_permissions()))
        total = self._count_permission_keys()
        suffix = "selection" if selected == 1 else "selections"
        self.lbl_perm_count.setText(f"{selected}/{total} {suffix}")

    def _count_permission_keys(self):
        count = 0
        for i in range(self.tree_perms.topLevelItemCount()):
            count += self._count_item_keys(self.tree_perms.topLevelItem(i))
        return count

    def _count_item_keys(self, item):
        count = 1 if item.data(0, Qt.UserRole) else 0
        for i in range(item.childCount()):
            count += self._count_item_keys(item.child(i))
        return count

    def filter_permissions_tree(self):
        query = self._normalise_permission_search(self.inp_perm_search.text())
        auto_only = self.chk_auto_only.isChecked()
        for i in range(self.tree_perms.topLevelItemCount()):
            item = self.tree_perms.topLevelItem(i)
            visible = self._filter_permission_item(item, query, auto_only)
            item.setHidden(not visible)

    def _normalise_permission_search(self, text):
        raw = str(text or "").strip().lower()
        folded = _fold_search_text(raw)
        for prefix in ("cle technique:", "cle:", "key:", "permission_key:"):
            if folded.startswith(prefix):
                return raw[len(prefix):].strip()
        return raw

    def _filter_permission_item(self, item, query, auto_only):
        key = str(item.data(0, Qt.UserRole) or "")
        searchable_values = (item.text(0), item.text(1), key, item.toolTip(0), item.toolTip(1))
        is_auto = bool(item.data(0, Qt.UserRole + 1))
        child_visible = False
        for i in range(item.childCount()):
            child = item.child(i)
            child_match = self._filter_permission_item(child, query, auto_only)
            child.setHidden(not child_match)
            child_visible = child_visible or child_match
        query_match = not query or any(self._search_contains(value, query) for value in searchable_values)
        auto_match = not auto_only or is_auto or child_visible
        visible = (query_match and auto_match) or child_visible
        if visible and (query or auto_only):
            item.setExpanded(True)
        return visible

    @staticmethod
    def _search_contains(value, query):
        value = str(value or "").lower()
        query = str(query or "").lower()
        if query in value:
            return True
        folded_query = _fold_search_text(query)
        return bool(folded_query and folded_query in _fold_search_text(value))


class UsersManagementView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.current_edit_id = None
        self._current_permissions_json = "[]"
        self._touch_keyboard = None
        self._users_cache = []
        self._permission_profiles = []
        self._permission_registry_token = None
        self._runtime_permission_refreshing = False
        self.init_ui()

    def init_ui(self):
        self.setObjectName("UsersManagementView")
        self._apply_styles()

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(10)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Utilisateurs et permissions")
        title.setObjectName("pageTitle")
        self.lbl_user_count = QLabel("0 utilisateur")
        self.lbl_user_count.setObjectName("mutedLabel")
        title_box.addWidget(title)
        title_box.addWidget(self.lbl_user_count)
        header.addLayout(title_box)
        header.addStretch()

        self.btn_refresh = self._make_button("Actualiser", "fa5s.sync")
        self.btn_refresh.clicked.connect(self.refresh_view_data)
        self.btn_new_top = self._make_button("Nouveau", "fa5s.plus")
        self.btn_new_top.clicked.connect(self.clear_form)
        header.addWidget(self.btn_refresh)
        header.addWidget(self.btn_new_top)
        main_layout.addLayout(header)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(8)
        main_layout.addWidget(splitter, 1)

        splitter.addWidget(self._build_users_panel())
        splitter.addWidget(self._build_editor_panel())
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([360, 860])

        defer_initial_load(self, self.refresh_view_data)

    def _build_users_panel(self):
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        panel_title = QLabel("Comptes")
        panel_title.setObjectName("sectionTitle")
        layout.addWidget(panel_title)

        self.inp_user_search = QLineEdit()
        self.inp_user_search.setPlaceholderText("Rechercher utilisateur, role, etat...")
        self.inp_user_search.setClearButtonEnabled(True)
        self.inp_user_search.textChanged.connect(self.filter_users_table)
        apply_touch_input_defaults(self.inp_user_search)
        search_row = QHBoxLayout()
        search_row.addWidget(self.inp_user_search, 1)
        self.btn_user_search_keyboard = self._make_button("Clavier", "fa5s.keyboard")
        self.btn_user_search_keyboard.clicked.connect(lambda: self.open_virtual_keyboard(self.inp_user_search))
        search_row.addWidget(self.btn_user_search_keyboard)
        layout.addLayout(search_row)

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Utilisateur", "Nom complet", "Role", "Etat"])
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.clicked.connect(self.on_table_click)
        apply_touch_table_defaults(self.table)
        layout.addWidget(self.table, 1)

        footer = QHBoxLayout()
        self.btn_delete = self._make_button("Supprimer", "fa5s.trash", danger=True)
        self.btn_delete.clicked.connect(self.delete_user)
        footer.addStretch()
        footer.addWidget(self.btn_delete)
        layout.addLayout(footer)
        return panel

    def _build_editor_panel(self):
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        form_box = QGroupBox("Fiche utilisateur")
        form_layout = QVBoxLayout(form_box)
        form_header = QHBoxLayout()
        self.lbl_form_mode = QLabel("Nouveau compte")
        self.lbl_form_mode.setObjectName("sectionTitle")
        self.chk_active = QCheckBox("Compte actif")
        self.chk_active.setChecked(True)
        form_header.addWidget(self.lbl_form_mode)
        form_header.addStretch()
        form_header.addWidget(self.chk_active)
        form_layout.addLayout(form_header)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setFormAlignment(Qt.AlignTop)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        self.inp_username = QLineEdit()
        self.inp_fullname = QLineEdit()
        self.inp_password = QLineEdit()
        self.inp_password.setEchoMode(QLineEdit.Password)
        self.inp_password.setPlaceholderText("Vide = garder le mot de passe actuel")
        self.combo_role = QComboBox()
        self.combo_role.addItems(["Sales", "Manager", "Admin", "Artisan"])
        for widget in (self.inp_username, self.inp_fullname, self.inp_password, self.combo_role):
            apply_touch_input_defaults(widget)
        self.btn_toggle_user_password = self._make_button("Afficher", "fa5s.eye")
        self.btn_toggle_user_password.setCheckable(True)
        self.btn_toggle_user_password.clicked.connect(self.toggle_user_password_visibility)

        form.addRow("Nom d'utilisateur", self.inp_username)
        form.addRow("Nom complet", self.inp_fullname)
        password_row = QHBoxLayout()
        password_row.addWidget(self.inp_password, 1)
        password_row.addWidget(self.btn_toggle_user_password)
        form.addRow("Mot de passe", password_row)
        form.addRow("Role", self.combo_role)
        form_layout.addLayout(form)

        actions = QHBoxLayout()
        self.btn_form_keyboard = self._make_button("Clavier", "fa5s.keyboard")
        self.btn_form_keyboard.clicked.connect(lambda: self.open_virtual_keyboard(self.inp_username))
        self.btn_cancel = self._make_button("Nouveau", "fa5s.plus")
        self.btn_cancel.clicked.connect(self.clear_form)
        self.btn_save = self._make_button("Creer utilisateur", "fa5s.save", primary=True)
        self.btn_save.clicked.connect(self.save_user)
        actions.addWidget(self.btn_form_keyboard)
        actions.addStretch()
        actions.addWidget(self.btn_cancel)
        actions.addWidget(self.btn_save)
        form_layout.addLayout(actions)
        layout.addWidget(form_box)

        permissions_box = QGroupBox("Droits et acces")
        permissions_layout = QVBoxLayout(permissions_box)
        permissions_layout.setSpacing(8)

        profiles_layout = QHBoxLayout()
        self.cmb_permission_profile = QComboBox()
        self.cmb_permission_profile.setMinimumWidth(260)
        self.cmb_permission_profile.currentIndexChanged.connect(self.sync_profile_buttons)
        self.btn_apply_profile = self._make_button("Appliquer", "fa5s.magic")
        self.btn_apply_profile.clicked.connect(self.apply_selected_profile)
        self.btn_grant_profile = self._make_button("Attribuer au compte", "fa5s.user-check", primary=True)
        self.btn_grant_profile.clicked.connect(self.grant_selected_profile_to_user)
        self.btn_save_profile = self._make_button("Enregistrer comme profil", "fa5s.bookmark")
        self.btn_save_profile.clicked.connect(self.save_current_profile)
        self.btn_delete_profile = self._make_button("Supprimer profil", "fa5s.trash", danger=True)
        self.btn_delete_profile.clicked.connect(self.delete_selected_profile)
        profiles_layout.addWidget(QLabel("Profil:"))
        profiles_layout.addWidget(self.cmb_permission_profile, 1)
        profiles_layout.addWidget(self.btn_apply_profile)
        profiles_layout.addWidget(self.btn_grant_profile)
        profiles_layout.addWidget(self.btn_save_profile)
        profiles_layout.addWidget(self.btn_delete_profile)
        permissions_layout.addLayout(profiles_layout)

        self.lbl_profile_description = QLabel("")
        self.lbl_profile_description.setObjectName("profileDescription")
        self.lbl_profile_description.setWordWrap(True)
        permissions_layout.addWidget(self.lbl_profile_description)

        permission_toolbar = QHBoxLayout()
        self.inp_perm_search = QLineEdit()
        self.inp_perm_search.setPlaceholderText("Rechercher permission ou Cle technique...")
        self.inp_perm_search.setClearButtonEnabled(True)
        self.inp_perm_search.textChanged.connect(self.filter_permissions_tree)
        apply_touch_input_defaults(self.inp_perm_search)
        self.chk_auto_only = QCheckBox("Auto seulement")
        self.chk_auto_only.stateChanged.connect(self.filter_permissions_tree)
        self.lbl_perm_count = QLabel("0 selection")
        self.lbl_perm_count.setObjectName("countPill")
        self.btn_perm_search_keyboard = self._make_button("Clavier", "fa5s.keyboard")
        self.btn_perm_search_keyboard.clicked.connect(lambda: self.open_virtual_keyboard(self.inp_perm_search))

        permission_toolbar.addWidget(self.inp_perm_search, 1)
        permission_toolbar.addWidget(self.btn_perm_search_keyboard)
        permission_toolbar.addWidget(self.chk_auto_only)
        permission_toolbar.addWidget(self.lbl_perm_count)
        permissions_layout.addLayout(permission_toolbar)

        tree_actions = QHBoxLayout()
        self.btn_refresh_runtime_perms = self._make_button("Actualiser UI", "fa5s.sync-alt")
        self.btn_refresh_runtime_perms.clicked.connect(
            lambda: self.refresh_runtime_permissions(force=True, show_message=True)
        )
        self.btn_large_perms = self._make_button("Vue large", "fa5s.external-link-alt")
        self.btn_large_perms.clicked.connect(self.open_permissions_large_view)
        self.btn_expand_perms = self._make_button("Ouvrir", "fa5s.expand-alt")
        self.btn_expand_perms.clicked.connect(lambda: self.tree_perms.expandAll())
        self.btn_collapse_perms = self._make_button("Fermer", "fa5s.compress-alt")
        self.btn_collapse_perms.clicked.connect(lambda: self.tree_perms.collapseAll())
        self.btn_check_all = self._make_button("Tout autoriser", "fa5s.check-double")
        self.btn_check_all.clicked.connect(lambda: self.set_all_permissions_state(Qt.Checked))
        self.btn_uncheck_all = self._make_button("Tout retirer", "fa5s.times")
        self.btn_uncheck_all.clicked.connect(lambda: self.set_all_permissions_state(Qt.Unchecked))
        tree_actions.addWidget(self.btn_refresh_runtime_perms)
        tree_actions.addWidget(self.btn_large_perms)
        tree_actions.addWidget(self.btn_expand_perms)
        tree_actions.addWidget(self.btn_collapse_perms)
        tree_actions.addStretch()
        tree_actions.addWidget(self.btn_check_all)
        tree_actions.addWidget(self.btn_uncheck_all)
        permissions_layout.addLayout(tree_actions)

        self.tree_perms = QTreeWidget()
        self.tree_perms.setColumnCount(2)
        self.tree_perms.setHeaderLabels(["Permission", "Cle technique"])
        self.tree_perms.setAlternatingRowColors(True)
        self.tree_perms.setUniformRowHeights(True)
        self.tree_perms.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree_perms.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree_perms.itemChanged.connect(self.handle_item_changed)
        apply_touch_table_defaults(self.tree_perms)
        self.build_permissions_tree()
        self.load_permission_profiles()
        permissions_layout.addWidget(self.tree_perms, 1)
        layout.addWidget(permissions_box, 1)
        return panel

    def _apply_styles(self):
        self.setStyleSheet(
            """
            #UsersManagementView {
                background: #f5f7f9;
                color: #1f2933;
                font-size: 13px;
            }
            #pageTitle {
                font-size: 22px;
                font-weight: 700;
                color: #17202a;
            }
            #sectionTitle {
                font-size: 15px;
                font-weight: 700;
                color: #17202a;
            }
            #mutedLabel {
                color: #6b7280;
            }
            #countPill {
                background: #eef3f7;
                color: #34495e;
                border: 1px solid #d8e0e7;
                border-radius: 4px;
                padding: 5px 9px;
                font-weight: 600;
            }
            #profileDescription {
                background: #f8fafc;
                color: #566573;
                border: 1px solid #d9e1e8;
                border-radius: 4px;
                padding: 7px 9px;
            }
            QFrame#panel, QGroupBox {
                background: #ffffff;
                border: 1px solid #d9e1e8;
                border-radius: 6px;
            }
            QGroupBox {
                margin-top: 12px;
                padding: 12px;
                font-weight: 700;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
                color: #2f3b45;
            }
            QLineEdit, QComboBox {
                min-height: 30px;
                border: 1px solid #cfd8df;
                border-radius: 4px;
                padding: 4px 8px;
                background: #ffffff;
            }
            QPushButton {
                min-height: 30px;
                border: 1px solid #c9d3dc;
                border-radius: 4px;
                padding: 5px 10px;
                background: #ffffff;
                color: #24313d;
                font-weight: 600;
            }
            QPushButton:hover {
                background: #f0f5f8;
                border-color: #9fb1bf;
            }
            QPushButton[primary="true"] {
                background: #007572;
                color: #ffffff;
                border-color: #00635f;
            }
            QPushButton[primary="true"]:hover {
                background: #006a67;
            }
            QPushButton[danger="true"] {
                color: #b42318;
                border-color: #f0c7c2;
            }
            QTableWidget, QTreeWidget {
                border: 1px solid #d9e1e8;
                border-radius: 5px;
                background: #ffffff;
                alternate-background-color: #f8fafc;
                gridline-color: #eef2f6;
                selection-background-color: #dff2f1;
                selection-color: #17202a;
            }
            QHeaderView::section {
                background: #eef3f7;
                color: #34495e;
                border: none;
                border-right: 1px solid #d9e1e8;
                padding: 7px;
                font-weight: 700;
            }
            """
            + touch_button_stylesheet()
            + touch_input_stylesheet()
            + touch_table_stylesheet()
        )

    def _make_button(self, text, icon_name=None, primary=False, danger=False):
        button = QPushButton(text)
        if icon_name:
            color = "#ffffff" if primary else "#b42318" if danger else "#34495e"
            icon = qta.icon(icon_name, color=color)
            if icon is not None:
                button.setIcon(icon)
        apply_touch_button_defaults(button, primary=primary, danger=danger)
        return button

    def open_virtual_keyboard(self, target=None):
        if target is not None:
            target.setFocus(Qt.OtherFocusReason)
        if self._touch_keyboard is None:
            from ui.tools.virtual_keyboard import VirtualKeyboardDialog

            self._touch_keyboard = VirtualKeyboardDialog(self)
        self._touch_keyboard.show()
        self._touch_keyboard.raise_()

    def close_virtual_keyboard(self):
        keyboard = self._touch_keyboard
        if keyboard is None:
            return
        try:
            if keyboard.isVisible():
                keyboard.close()
        except RuntimeError:
            pass
        self._touch_keyboard = None

    def toggle_user_password_visibility(self, checked):
        self.inp_password.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password)
        self.btn_toggle_user_password.setText("Masquer" if checked else "Afficher")

    def build_permissions_tree(self):
        """Build the recursive tree from the central permission catalog."""
        self.tree_perms.blockSignals(True)
        self.tree_perms.clear()

        header_font = QFont()
        header_font.setBold(True)
        header_font.setPointSize(10)

        for node in get_permission_tree():
            self._add_permission_node(self.tree_perms, node, header_font, depth=0)

        self.tree_perms.expandToDepth(1)
        self.tree_perms.blockSignals(False)
        self.filter_permissions_tree()
        self.update_permission_count()
        self._permission_registry_token = self._runtime_registry_token()

    def _runtime_registry_token(self):
        try:
            stat = get_auto_permissions_registry_path().stat()
        except OSError:
            return None
        return (stat.st_mtime_ns, stat.st_size)

    def load_permission_profiles(self, selected_id=None):
        self._permission_profiles = load_permission_profiles()
        current_id = selected_id or self.cmb_permission_profile.currentData()

        self.cmb_permission_profile.blockSignals(True)
        self.cmb_permission_profile.clear()
        for profile in self._permission_profiles:
            permissions = resolve_profile_permissions(profile)
            marker = "systeme" if profile.get("system") else "personnalise"
            label = f"{profile.get('name')} ({len(permissions)})"
            self.cmb_permission_profile.addItem(label, profile.get("id"))
            index = self.cmb_permission_profile.count() - 1
            tooltip = f"{profile.get('description') or ''}\nType: {marker}".strip()
            self.cmb_permission_profile.setItemData(index, tooltip, Qt.ToolTipRole)

        if current_id:
            index = self.cmb_permission_profile.findData(current_id)
            if index >= 0:
                self.cmb_permission_profile.setCurrentIndex(index)
        self.cmb_permission_profile.blockSignals(False)
        self.sync_profile_buttons()

    def selected_profile(self):
        profile_id = self.cmb_permission_profile.currentData()
        for profile in self._permission_profiles:
            if profile.get("id") == profile_id:
                return profile
        return None

    def sync_profile_buttons(self):
        profile = self.selected_profile()
        has_profile = profile is not None
        self.btn_apply_profile.setEnabled(has_profile)
        self.btn_grant_profile.setEnabled(has_profile)
        self.btn_delete_profile.setEnabled(has_profile and not profile.get("system"))
        if hasattr(self, "lbl_profile_description"):
            if profile:
                permissions_count = len(resolve_profile_permissions(profile))
                profile_type = "Profil systeme" if profile.get("system") else "Profil personnalise"
                description = profile.get("description") or "Aucune description."
                self.lbl_profile_description.setText(
                    f"{profile_type} - {permissions_count} permissions. {description}"
                )
            else:
                self.lbl_profile_description.setText("Aucun profil selectionne.")

    def apply_selected_profile(self):
        profile = self.selected_profile()
        if not profile:
            return
        permissions = resolve_profile_permissions(profile)
        self.set_permissions_from_json(json.dumps(permissions))
        self.inp_perm_search.clear()
        self.tree_perms.expandToDepth(1)

    def grant_selected_profile_to_user(self):
        profile = self.selected_profile()
        if not profile:
            return

        permissions = resolve_profile_permissions(profile)
        self.set_permissions_from_json(json.dumps(permissions))

        if not self.current_edit_id:
            QMessageBox.information(
                self,
                "Profil applique",
                "Le profil a ete applique au formulaire. Enregistrez l'utilisateur pour le conserver.",
            )
            return

        reply = QMessageBox.question(
            self,
            "Attribuer le profil",
            f"Attribuer le profil '{profile.get('name')}' a cet utilisateur maintenant ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        try:
            self.manager.users.update_permissions(self.current_edit_id, json.dumps(permissions))
            self.load_users()
            QMessageBox.information(self, "Succes", "Le profil a ete attribue a l'utilisateur.")
        except Exception as exc:
            QMessageBox.critical(self, "Erreur", str(exc))

    def save_current_profile(self):
        permissions = json.loads(self.get_selected_permissions())
        if not permissions:
            QMessageBox.warning(self, "Erreur", "Selectionnez au moins une permission avant de creer un profil.")
            return

        current_profile = self.selected_profile()
        default_name = ""
        default_description = ""
        if current_profile and not current_profile.get("system"):
            default_name = current_profile.get("name", "")
            default_description = current_profile.get("description", "")

        dialog = PermissionProfileDialog(
            self,
            name=default_name,
            description=default_description,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        name, description = dialog.get_data()
        if not name:
            QMessageBox.warning(self, "Erreur", "Le nom du profil est obligatoire.")
            return

        profile_id = (
            current_profile.get("id")
            if current_profile and not current_profile.get("system") and name == current_profile.get("name")
            else None
        )
        try:
            saved = save_permission_profile(name, permissions, description=description, profile_id=profile_id)
            self.load_permission_profiles(saved.get("id"))
            QMessageBox.information(self, "Succes", "Le profil de permissions a ete enregistre.")
        except Exception as exc:
            QMessageBox.critical(self, "Erreur", str(exc))

    def delete_selected_profile(self):
        profile = self.selected_profile()
        if not profile:
            return
        if profile.get("system"):
            QMessageBox.information(self, "Information", "Les profils systeme ne peuvent pas etre supprimes.")
            return

        reply = QMessageBox.question(
            self,
            "Supprimer profil",
            f"Supprimer le profil '{profile.get('name')}' ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        try:
            delete_permission_profile(profile.get("id"))
            self.load_permission_profiles()
        except Exception as exc:
            QMessageBox.critical(self, "Erreur", str(exc))

    def open_permissions_large_view(self):
        dialog = PermissionsTreeDialog(
            self,
            permissions_json=self.get_selected_permissions(),
            search_text=self.inp_perm_search.text(),
            auto_only=self.chk_auto_only.isChecked(),
        )
        if dialog.exec() != QDialog.Accepted:
            return
        self.set_permissions_from_json(dialog.get_selected_permissions())
        self.inp_perm_search.setText(dialog.inp_perm_search.text())
        self.chk_auto_only.setChecked(dialog.chk_auto_only.isChecked())
        self.filter_permissions_tree()
        self.update_permission_count()

    def _add_permission_node(self, parent, node, header_font, depth=0):
        item = QTreeWidgetItem(parent)
        key = node.get("key")
        label = node.get("label", key or node.get("id", ""))
        item.setText(0, label)
        item.setText(1, key or "")
        item.setData(0, Qt.UserRole, key)
        item.setData(0, Qt.UserRole + 1, bool(node.get("auto")))
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
        item.setCheckState(0, Qt.Unchecked)
        if key:
            item.setToolTip(0, f"{label}\n\nCle technique: {key}")
            item.setToolTip(1, key)

        icon_name = node.get("icon") or self._fallback_permission_icon(key)
        icon_color = "#007572" if depth == 0 else "#6b7280"
        if icon_name:
            icon = qta.icon(icon_name, color=icon_color)
            if icon is not None:
                item.setIcon(0, icon)

        if depth == 0:
            item.setFont(0, header_font)
            item.setForeground(0, QBrush(QColor("#17202a")))
            item.setBackground(0, QBrush(QColor("#eef3f7")))
        if bool(node.get("auto")):
            item.setForeground(0, QBrush(QColor("#275f8f")))
            item.setForeground(1, QBrush(QColor("#6b7280")))
        else:
            item.setForeground(1, QBrush(QColor("#7b8794")))

        for child_node in node.get("children", []):
            self._add_permission_node(item, child_node, header_font, depth + 1)
        return item

    def filter_permissions_tree(self):
        if not hasattr(self, "tree_perms"):
            return
        query = self._normalise_permission_search(self.inp_perm_search.text())
        auto_only = self.chk_auto_only.isChecked()
        for i in range(self.tree_perms.topLevelItemCount()):
            item = self.tree_perms.topLevelItem(i)
            visible = self._filter_permission_item(item, query, auto_only)
            item.setHidden(not visible)

    def _normalise_permission_search(self, text):
        raw = str(text or "").strip().lower()
        folded = self._fold_search_text(raw)
        for prefix in ("cle technique:", "cle:", "key:", "permission_key:"):
            if folded.startswith(prefix):
                return raw[len(prefix):].strip()
        return raw

    def _filter_permission_item(self, item, query, auto_only):
        key = str(item.data(0, Qt.UserRole) or "")
        searchable_values = (
            item.text(0),
            item.text(1),
            key,
            item.toolTip(0),
            item.toolTip(1),
        )
        is_auto = bool(item.data(0, Qt.UserRole + 1))

        child_visible = False
        for i in range(item.childCount()):
            child = item.child(i)
            child_match = self._filter_permission_item(child, query, auto_only)
            child.setHidden(not child_match)
            child_visible = child_visible or child_match

        query_match = not query or any(
            self._permission_search_contains(value, query)
            for value in searchable_values
        )
        auto_match = not auto_only or is_auto or child_visible
        visible = (query_match and auto_match) or child_visible
        if visible and (query or auto_only):
            item.setExpanded(True)
        return visible

    @staticmethod
    def _permission_search_contains(value, query):
        value = str(value or "").lower()
        query = str(query or "").lower()
        if query in value:
            return True
        folded_query = UsersManagementView._fold_search_text(query)
        return bool(folded_query and folded_query in UsersManagementView._fold_search_text(value))

    @staticmethod
    def _fold_search_text(value):
        return _fold_search_text(value)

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
        if key.startswith("auto_scope."):
            return "fa5s.window-maximize"
        return "fa5s.circle"

    def handle_item_changed(self, item, column):
        """Keep every level synchronized without Qt AutoTristate."""
        if column != 0:
            return
        self.tree_perms.blockSignals(True)

        state = item.checkState(0)
        if item.childCount() > 0 and state != Qt.PartiallyChecked:
            self._set_children_state(item, state)

        self._refresh_parent_state(item.parent())
        self.tree_perms.blockSignals(False)
        self.update_permission_count()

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
            if child_states and all(state == Qt.Checked for state in child_states):
                parent.setCheckState(0, Qt.Checked)
            elif child_states and all(state == Qt.Unchecked for state in child_states):
                parent.setCheckState(0, Qt.Unchecked)
            else:
                parent.setCheckState(0, Qt.PartiallyChecked)
            parent = parent.parent()

    def set_all_permissions_state(self, state):
        self.tree_perms.blockSignals(True)
        for i in range(self.tree_perms.topLevelItemCount()):
            item = self.tree_perms.topLevelItem(i)
            item.setCheckState(0, state)
            self._set_children_state(item, state)
        self.tree_perms.blockSignals(False)
        self.update_permission_count()

    def update_permission_count(self):
        selected = len(json.loads(self.get_selected_permissions()))
        total = self._count_permission_keys()
        suffix = "selection" if selected == 1 else "selections"
        self.lbl_perm_count.setText(f"{selected}/{total} {suffix}")

    def _count_permission_keys(self):
        count = 0
        for i in range(self.tree_perms.topLevelItemCount()):
            count += self._count_item_keys(self.tree_perms.topLevelItem(i))
        return count

    def _count_item_keys(self, item):
        count = 1 if item.data(0, Qt.UserRole) else 0
        for i in range(item.childCount()):
            count += self._count_item_keys(item.child(i))
        return count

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
        except Exception:
            perms_list = []

        perms_set = set(perms_list)
        for i in range(self.tree_perms.topLevelItemCount()):
            self._apply_permissions_to_item(self.tree_perms.topLevelItem(i), perms_set)

        self.tree_perms.blockSignals(False)
        self.update_permission_count()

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
        if child_states and all(state == Qt.Checked for state in child_states):
            item.setCheckState(0, Qt.Checked)
        elif key_selected or any(state != Qt.Unchecked for state in child_states):
            item.setCheckState(0, Qt.PartiallyChecked)
        else:
            item.setCheckState(0, Qt.Unchecked)
        return item.checkState(0)

    def load_users(self):
        self.table.setRowCount(0)
        try:
            self._users_cache = list(self.manager.users.get_all_users())
            self.lbl_user_count.setText(
                f"{len(self._users_cache)} utilisateur"
                if len(self._users_cache) == 1
                else f"{len(self._users_cache)} utilisateurs"
            )
            for row, user in enumerate(self._users_cache):
                self.table.insertRow(row)
                self._set_user_row(row, user)
            self.filter_users_table()
        except Exception as exc:
            logging.error("Error loading users: %s", exc)

    def _set_user_row(self, row, user):
        username_item = QTableWidgetItem(str(user.get("username") or ""))
        username_item.setData(Qt.UserRole, user)
        full_name_item = QTableWidgetItem(str(user.get("full_name") or ""))
        role_item = QTableWidgetItem(str(user.get("role") or ""))
        is_active = bool(user.get("is_active"))
        status_item = QTableWidgetItem("Actif" if is_active else "Inactif")
        status_item.setTextAlignment(Qt.AlignCenter)
        status_item.setForeground(QBrush(QColor("#007572" if is_active else "#b42318")))

        self.table.setItem(row, 0, username_item)
        self.table.setItem(row, 1, full_name_item)
        self.table.setItem(row, 2, role_item)
        self.table.setItem(row, 3, status_item)

    def filter_users_table(self):
        query = self.inp_user_search.text().strip().lower()
        for row in range(self.table.rowCount()):
            values = [
                self.table.item(row, col).text().lower()
                for col in range(self.table.columnCount())
                if self.table.item(row, col)
            ]
            self.table.setRowHidden(row, bool(query) and not any(query in value for value in values))

    def on_table_click(self, *args):
        row = self.table.currentRow()
        if row < 0:
            return
        data = self.table.item(row, 0).data(Qt.UserRole)
        self.current_edit_id = data["id"]
        self._current_permissions_json = data.get("permissions", "[]")
        self.lbl_form_mode.setText(f"Modification: {data.get('username', '')}")
        self.inp_username.setText(data.get("username", ""))
        self.inp_fullname.setText(data.get("full_name", ""))
        self.inp_password.clear()
        self.combo_role.setCurrentText(data.get("role", "Sales"))
        self.chk_active.setChecked(bool(data.get("is_active")))
        self.set_permissions_from_json(self._current_permissions_json)
        self.btn_save.setText("Enregistrer")

    def refresh_view_data(self):
        """Reload users and display newly stored permissions without scanning the UI."""
        if self._permission_registry_token != self._runtime_registry_token():
            current_permissions = self.get_selected_permissions()
            self.build_permissions_tree()
            self.load_permission_profiles()
            self.set_permissions_from_json(current_permissions)
        self.load_users()

    def _refresh_runtime_permissions_if_missing(self):
        if not self._runtime_permissions_ready():
            self.refresh_runtime_permissions(force=False, show_message=False)

    def refresh_runtime_permissions(self, force=False, show_message=False):
        if self._runtime_permission_refreshing:
            return

        current_permissions = self.get_selected_permissions() if hasattr(self, "tree_perms") else "[]"
        search_text = self.inp_perm_search.text() if hasattr(self, "inp_perm_search") else ""
        auto_only = self.chk_auto_only.isChecked() if hasattr(self, "chk_auto_only") else False
        counts = self._runtime_permission_counts()

        self._runtime_permission_refreshing = True
        button = getattr(self, "btn_refresh_runtime_perms", None)
        if button is not None:
            button.setEnabled(False)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if force or not self._runtime_permissions_ready(counts):
                counts = self._discover_runtime_permissions()
            else:
                self._scan_loaded_permission_surfaces()
                counts = self._runtime_permission_counts()

            self.build_permissions_tree()
            self.load_permission_profiles()
            self.set_permissions_from_json(current_permissions)
            self.inp_perm_search.setText(search_text)
            self.chk_auto_only.setChecked(auto_only)
            self.filter_permissions_tree()
        finally:
            QApplication.restoreOverrideCursor()
            if button is not None:
                button.setEnabled(True)
            self._runtime_permission_refreshing = False

        if show_message:
            QMessageBox.information(
                self,
                "Permissions",
                "Actualisation terminee.\n"
                f"Tables detectees: {int((counts or {}).get('tables') or 0)}\n"
                f"Colonnes detectees: {int((counts or {}).get('columns') or 0)}\n"
                f"Elements auto: {int((counts or {}).get('items') or 0)}",
            )

    def _discover_runtime_permissions(self):
        window = self.window()
        discover_now = getattr(window, "refresh_auto_permission_discovery_now", None)
        if callable(discover_now):
            return discover_now()

        self._scan_loaded_permission_surfaces()
        return self._runtime_permission_counts()

    def _runtime_permission_counts(self):
        window = self.window()
        counts = getattr(window, "_auto_permission_registry_counts", None)
        if callable(counts):
            return counts()
        return {"tables": 0, "columns": 0, "items": 0}

    def _runtime_permissions_ready(self, counts=None):
        counts = counts or self._runtime_permission_counts()
        tables = int((counts or {}).get("tables") or 0)
        columns = int((counts or {}).get("columns") or 0)
        return bool(tables and columns >= tables * 2)

    def _scan_loaded_permission_surfaces(self):
        window = self.window()
        controller = getattr(window, "auto_permissions", None)
        if controller is not None:
            controller.scan(window)

    @staticmethod
    def _permissions_from_json(json_str):
        try:
            permissions = json.loads(json_str) if json_str else []
            if isinstance(permissions, str):
                permissions = json.loads(permissions)
        except Exception:
            permissions = []
        if not isinstance(permissions, list):
            return []
        return [str(permission) for permission in permissions if permission]

    @staticmethod
    def _is_sensitive_permission_key(key):
        folded = str(key or "").casefold()
        markers = (
            "admin",
            "user_manage",
            "users_manage",
            "permission",
            "import",
            "publish",
            "override",
            "reverse",
            "regularise",
            "regulariser",
            "withdraw",
            "retirer",
        )
        return any(marker in folded for marker in markers)

    def _permission_label_map(self):
        if not hasattr(self, "tree_perms"):
            return {}
        labels = {}

        def collect(item):
            key = item.data(0, Qt.UserRole)
            if key:
                labels[str(key)] = item.text(0)
            for index in range(item.childCount()):
                collect(item.child(index))

        for index in range(self.tree_perms.topLevelItemCount()):
            collect(self.tree_perms.topLevelItem(index))
        return labels

    def _stored_permissions_for_current_user(self):
        current_edit_id = getattr(self, "current_edit_id", None)
        if current_edit_id is None:
            return "[]"
        if getattr(self, "_current_permissions_json", None):
            return self._current_permissions_json
        for user in getattr(self, "_users_cache", []):
            if user.get("id") == current_edit_id:
                return user.get("permissions", "[]")
        return "[]"

    def _format_permission_list(self, keys):
        labels = UsersManagementView._permission_label_map(self)
        visible = list(keys[:10])
        lines = [f"- {labels.get(key, key)} ({key})" for key in visible]
        if len(keys) > len(visible):
            lines.append(f"- ... +{len(keys) - len(visible)} autre(s)")
        return "\n".join(lines) if lines else "- Aucun changement"

    def build_permission_change_summary(self, before_json, after_json):
        before = set(UsersManagementView._permissions_from_json(before_json))
        after = set(UsersManagementView._permissions_from_json(after_json))
        added = sorted(after - before)
        removed = sorted(before - after)
        sensitive = sorted(
            key for key in set(added + removed) if UsersManagementView._is_sensitive_permission_key(key)
        )
        summary = (
            "Permissions ajoutees:\n"
            f"{UsersManagementView._format_permission_list(self, added)}\n\n"
            "Permissions retirees:\n"
            f"{UsersManagementView._format_permission_list(self, removed)}"
        )
        if sensitive:
            summary += (
                "\n\nAttention: cette modification touche une permission sensible "
                "(administration, import, publication ou remplacement)."
            )
        return {
            "added": added,
            "removed": removed,
            "sensitive": sensitive,
            "text": summary,
        }

    def confirm_permission_changes(self, before_json, after_json):
        if not hasattr(self, "tree_perms"):
            return True
        change = UsersManagementView.build_permission_change_summary(self, before_json, after_json)
        if not change["added"] and not change["removed"]:
            return True
        title = "Confirmer permissions sensibles" if change["sensitive"] else "Confirmer les permissions"
        message = (
            "Verifiez les droits qui seront enregistres pour ce compte.\n\n"
            f"{change['text']}\n\n"
            "Confirmer l'enregistrement ?"
        )
        reply = QMessageBox.question(
            self,
            title,
            message,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return reply == QMessageBox.Yes

    def save_user(self):
        username = self.inp_username.text().strip()
        if not username:
            QMessageBox.warning(self, "Erreur", "Le nom d'utilisateur est obligatoire.")
            return

        permissions = self.get_selected_permissions()
        if not self.current_edit_id and not self.inp_password.text():
            QMessageBox.warning(self, "Erreur", "Le mot de passe est obligatoire pour un nouveau compte.")
            return
        before_permissions = UsersManagementView._stored_permissions_for_current_user(self)
        if not UsersManagementView.confirm_permission_changes(self, before_permissions, permissions):
            return

        try:
            if self.current_edit_id:
                self.manager.users.update_user(
                    self.current_edit_id,
                    self.inp_fullname.text(),
                    self.combo_role.currentText(),
                    self.chk_active.isChecked(),
                )
                self.manager.users.update_permissions(self.current_edit_id, permissions)
                if self.inp_password.text():
                    self.manager.users.change_password(self.current_edit_id, self.inp_password.text())
            else:
                self.manager.users.add_user(
                    username,
                    self.inp_password.text(),
                    self.inp_fullname.text(),
                    self.combo_role.currentText(),
                    permissions=permissions,
                )

            self.load_users()
            self.clear_form()
        except Exception as exc:
            QMessageBox.critical(self, "Erreur", str(exc))

    def delete_user(self):
        if not self.current_edit_id:
            QMessageBox.information(self, "Information", "Selectionnez un utilisateur a supprimer.")
            return
        if QMessageBox.question(self, "Confirmation", "Voulez-vous supprimer cet utilisateur ?") == QMessageBox.Yes:
            self.manager.users.delete_user(self.current_edit_id)
            self.load_users()
            self.clear_form()

    def clear_form(self):
        self.current_edit_id = None
        self._current_permissions_json = "[]"
        self.lbl_form_mode.setText("Nouveau compte")
        self.inp_username.clear()
        self.inp_fullname.clear()
        self.inp_password.clear()
        self.combo_role.setCurrentText("Sales")
        self.chk_active.setChecked(True)
        self.set_permissions_from_json("[]")
        self.btn_save.setText("Creer utilisateur")
        self.table.clearSelection()

    def closeEvent(self, event):
        self.close_virtual_keyboard()
        super().closeEvent(event)
