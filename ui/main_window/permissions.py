import hashlib
import json
import logging

import qtawesome as qta
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QTabWidget, QVBoxLayout, QWidget

from permissions.catalog import expand_permission_keys
from ui.auto_permissions import TABLE_TYPES, set_permission_scope
from ui.ui_customization import is_layout_hidden, layout_structure


class MainWindowPermissionsMixin:
    """Permission checks, scoped tabs, and runtime permission discovery."""

    def _parse_permissions(self):
        """تفكيك الصلاحيات بشكل آمن ومتوافق مع نظام إدارة المستخدمين"""
        if hasattr(self.data_manager.users, "get_user_permissions"):
            return expand_permission_keys(self.data_manager.users.get_user_permissions(self.current_user))

        perms_str = self.current_user.get("permissions", "[]")
        try:
            if isinstance(perms_str, list):
                return expand_permission_keys(perms_str)
            return expand_permission_keys(json.loads(perms_str))
        except Exception as exc:
            logging.error("Error parsing permissions: %s", exc)
            return []

    def has_permission(self, perm_key):
        """التحقق من الصلاحية بعد توسيع صلاحيات الأب في الشجرة."""
        if self._is_admin_user():
            return True
        self._ensure_permission_cache_current()
        return perm_key in self.user_permissions_set

    def _permission_signature(self):
        if self._is_admin_user():
            return f"admin:{self.current_user.get('id', '')}"
        self._ensure_permission_cache_current()
        return self._permission_signature_cache

    def _ensure_permission_cache_current(self):
        source_token = self._current_permission_source_token()
        if source_token != self._permission_source_token or self._permission_signature_cache is None:
            fresh_permissions = self._parse_permissions()
            fresh_permissions_set = set(fresh_permissions)
            self._permission_source_token = source_token
            self.user_permissions = fresh_permissions
            self.user_permissions_set = fresh_permissions_set
            payload = "\n".join(sorted(str(key) for key in self.user_permissions_set))
            digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()
            self._permission_signature_cache = f"user:{self.current_user.get('id', '')}:{digest}"

    def _current_permission_source_token(self):
        raw_permissions = self.current_user.get("permissions", "[]")
        try:
            return json.dumps(raw_permissions, ensure_ascii=False, sort_keys=True)
        except TypeError:
            return str(raw_permissions)

    def _is_admin_user(self):
        return self.current_user.get("role") == "Admin"

    def _automatic_auto_permissions_enabled(self):
        # Admin can manually discover keys; scanning every live control has no access-control benefit.
        return not self._is_admin_user()

    def _scope_widget(self, widget, permission_key, label=None):
        return set_permission_scope(widget, permission_key, label)

    def _add_scoped_tab(self, tabs, widget, permission_key, label, icon=None):
        self._scope_widget(widget, permission_key, label)
        if icon is None:
            tabs.addTab(widget, label)
        else:
            tabs.addTab(widget, icon, label)
        widget._layout_tab_permission_key = permission_key
        return widget

    def _add_lazy_scoped_tab(self, tabs, factory, permission_key, label, icon=None):
        placeholder = QWidget()
        placeholder._lazy_tab_factory = factory
        placeholder._lazy_tab_permission_key = permission_key
        placeholder._lazy_tab_label = label
        layout = QVBoxLayout(placeholder)
        layout.setContentsMargins(20, 20, 20, 20)
        loading = QLabel("Le contenu sera charge lors de l'ouverture de cet onglet.")
        loading.setAlignment(Qt.AlignCenter)
        layout.addWidget(loading, 1)
        self._scope_widget(placeholder, permission_key, label)
        if icon is None:
            tabs.addTab(placeholder, label)
        else:
            tabs.addTab(placeholder, icon, label)
        placeholder._layout_tab_permission_key = permission_key
        return placeholder

    def _ensure_lazy_tab_loaded(self, tabs, index=None):
        if not isinstance(tabs, QTabWidget):
            return None
        index = tabs.currentIndex() if index is None else index
        if index < 0:
            return None
        widget = tabs.widget(index)
        factory = getattr(widget, "_lazy_tab_factory", None)
        if not callable(factory):
            return widget

        permission_key = getattr(widget, "_lazy_tab_permission_key", None)
        label = getattr(widget, "_lazy_tab_label", tabs.tabText(index))
        icon = tabs.tabIcon(index)
        title = tabs.tabText(index)
        tooltip = tabs.tabToolTip(index)

        built = factory()
        if permission_key:
            self._scope_widget(built, permission_key, label)

        tabs.blockSignals(True)
        tabs.removeTab(index)
        if icon.isNull():
            tabs.insertTab(index, built, title)
        else:
            tabs.insertTab(index, built, icon, title)
        tabs.setTabToolTip(index, tooltip)
        built._layout_tab_permission_key = permission_key
        tabs.setCurrentIndex(index)
        tabs.blockSignals(False)
        return built

    def _apply_tab_layout(self, tabs, page_key):
        if not isinstance(tabs, QTabWidget) or not page_key:
            return tabs

        page_layout = layout_structure(self.get_ui_customization_config()).get("tabs", {}).get(page_key, {})
        order = page_layout.get("order") or []
        advanced = set(page_layout.get("advanced") or [])
        hidden = set(page_layout.get("hidden") or [])

        tab_items = []
        while tabs.count():
            widget = tabs.widget(0)
            title = tabs.tabText(0)
            icon = tabs.tabIcon(0)
            tooltip = tabs.tabToolTip(0)
            key = getattr(widget, "_layout_tab_permission_key", "")
            tabs.removeTab(0)
            if key and (key in hidden or is_layout_hidden(self.get_ui_customization_config(), key)):
                widget.setParent(None)
                widget.deleteLater()
                continue
            tab_items.append({
                "key": str(key or ""),
                "widget": widget,
                "title": title,
                "icon": icon,
                "tooltip": tooltip,
            })

        def order_index(item):
            key = item.get("key")
            return order.index(key) if key in order else len(order)

        tab_items.sort(key=order_index)
        normal_items = [item for item in tab_items if item["key"] not in advanced]
        advanced_items = [item for item in tab_items if item["key"] in advanced]

        for item in normal_items:
            self._insert_prepared_tab(tabs, item)

        if advanced_items:
            advanced_tabs = QTabWidget()
            advanced_tabs.setProperty("permission_scope_key", f"{page_key}.advanced")
            advanced_tabs.setProperty("permission_scope_label", "Avance")
            for item in advanced_items:
                self._insert_prepared_tab(advanced_tabs, item)
            tabs.addTab(advanced_tabs, qta.icon("fa5s.layer-group"), "Avance")
        return tabs

    def _insert_prepared_tab(self, tabs, item):
        icon = item["icon"]
        if icon.isNull():
            index = tabs.addTab(item["widget"], item["title"])
        else:
            index = tabs.addTab(item["widget"], icon, item["title"])
        tabs.setTabToolTip(index, item.get("tooltip", ""))
        item["widget"]._layout_tab_permission_key = item.get("key", "")

    def _bind_scoped_dialog(self, dialog, permission_key, label=None):
        if self._automatic_auto_permissions_enabled():
            self.auto_permissions.bind(dialog, permission_key, label or permission_key)
        else:
            self._scope_widget(dialog, permission_key, label or permission_key)
        return dialog

    def _page_permission_key(self, page_id):
        return {
            0: "nav_dashboard",
            1: "nav_inventory",
            2: "nav_sales",
            3: "nav_partners",
            4: "nav_services",
            5: "nav_finance",
            6: "nav_data",
            7: "nav_settings",
            8: "nav_reports",
            9: "nav_history",
            10: "nav_market",
            11: "nav_versement",
            12: "nav_client_commands",
            13: "nav_inventory_count",
            14: "nav_official_suppliers",
        }.get(page_id)

    def _page_permission_label(self, page_id):
        return {
            0: "Tableau de Bord",
            1: "Stock",
            2: "Point de Vente",
            3: "Partenaires",
            4: "Atelier",
            5: "Finance",
            6: "Donnees de Base",
            7: "Parametres",
            8: "Rapports",
            9: "Tracabilite",
            10: "Marche",
            11: "Versements & Dettes",
            12: "Commandes Client",
            13: "Inventaire Physique",
            14: "Fournisseurs Officiels",
        }.get(page_id)

    def _open_first_available_page(self):
        """فتح أول صفحة يملك المستخدم صلاحية الوصول إليها بدلاً من الصفر دائماً"""
        for button in self.nav_group.buttons():
            page_id = self.nav_group.id(button)
            self.switch_page(page_id)
            button.setChecked(True)
            return

    def refresh_auto_permission_discovery_now(self):
        """Synchronously discover runtime permissions for all loaded application pages."""
        if not self._is_admin_user():
            return {"tables": 0, "columns": 0, "items": 0}

        already_priming = getattr(self, "_auto_permission_priming", False)
        self._auto_permission_priming = True
        try:
            for page_id in range(self.content_area.count()):
                try:
                    widget = self._load_page(page_id)
                    if widget is not None:
                        self._scan_auto_permissions_deep(widget)
                        QApplication.processEvents()
                except Exception as exc:
                    logging.warning("Auto permission discovery skipped page %s: %s", page_id, exc)

            self.auto_permissions.scan(self)
            self.auto_permissions.registry.flush()
            return self._auto_permission_registry_counts()
        finally:
            self._auto_permission_priming = bool(already_priming)

    def _auto_permission_registry_counts(self):
        try:
            permissions = self.auto_permissions.registry.load().get("permissions", {})
        except Exception:
            permissions = {}
        if isinstance(permissions, dict):
            items = list(permissions.values())
        elif isinstance(permissions, list):
            items = permissions
        else:
            items = []

        tables = 0
        columns = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            record_type = str(item.get("record_type") or "")
            control_type = str(item.get("control_type") or "")
            container_class = str(item.get("container_class") or "").lower()
            if record_type == "table_column":
                columns += 1
            elif record_type == "container" and control_type == "data_container" and "table" in container_class:
                tables += 1
        return {"tables": tables, "columns": columns, "items": len(items)}

    def _table_widget_count(self, widget):
        if widget is None:
            return 0
        return len(self._table_widgets_under(widget))

    def _visible_table_column_count(self, widget):
        if widget is None:
            return 0
        total = 0
        for table in self._table_widgets_under(widget):
            try:
                if hasattr(table, "columnCount"):
                    total += int(table.columnCount())
                    continue
                model = table.model() if hasattr(table, "model") else None
                if model is not None:
                    total += int(model.columnCount())
            except RuntimeError:
                continue
        return total

    def _table_widgets_under(self, widget):
        tables = []
        if isinstance(widget, TABLE_TYPES):
            tables.append(widget)
        for table_type in TABLE_TYPES:
            try:
                tables.extend(widget.findChildren(table_type))
            except RuntimeError:
                continue

        unique = []
        seen = set()
        for table in tables:
            marker = id(table)
            if marker in seen:
                continue
            seen.add(marker)
            unique.append(table)
        return unique

    def _scan_auto_permissions_deep(self, widget):
        if widget is None:
            return
        self._load_all_lazy_permission_tabs(widget)
        self.auto_permissions.scan(widget)

    def _load_all_lazy_permission_tabs(self, widget):
        if widget is None:
            return

        tab_widgets = []
        if isinstance(widget, QTabWidget):
            tab_widgets.append(widget)
        tab_widgets.extend(widget.findChildren(QTabWidget))

        for tabs in tab_widgets:
            current_index = tabs.currentIndex()
            signals_blocked = tabs.blockSignals(True)
            try:
                index = 0
                while index < tabs.count():
                    child = tabs.widget(index)
                    if getattr(child, "_lazy_tab_factory", None):
                        child = self._ensure_lazy_tab_loaded(tabs, index)
                    elif getattr(child, "_lazy_factory", None):
                        owner = self._lazy_tab_owner(tabs)
                        if owner is not None:
                            child = owner._load_lazy_tab_at(index)
                    if child is not None:
                        self._load_all_lazy_permission_tabs(child)
                    index += 1
            finally:
                if 0 <= current_index < tabs.count():
                    tabs.setCurrentIndex(current_index)
                tabs.blockSignals(signals_blocked)

    def _lazy_tab_owner(self, tabs):
        current = tabs.parentWidget() if isinstance(tabs, QWidget) else None
        while current is not None:
            if hasattr(current, "_load_lazy_tab_at"):
                return current
            current = current.parentWidget()
        return None
