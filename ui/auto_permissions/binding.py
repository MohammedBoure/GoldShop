"""Binding and enforcement operations for automatic UI permissions."""

from __future__ import annotations

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QWidget

from permissions.catalog import is_static_permission_key
from ui.auto_permissions.support import (
    TABLE_TYPES,
    _AUTO_CONTAINER_KEY_PROP,
    _AUTO_CONTAINER_LABEL_PROP,
    _AUTO_DISPLAY_KEY_PROP,
    _BOUND_PROP,
    _COLUMN_DENIED_PROP,
    _COLUMN_KEYS_PROP,
    _COLUMN_METADATA_PROP,
    _COLUMN_SCAN_MODEL_ID_PROP,
    _COLUMN_TOOLTIPS_PROP,
    _DENIED_STATE_PROP,
    _DIRTY_PROP,
    _FAST_REUSE_READY_PROP,
    _FILTER_PROP,
    _IGNORE_PROP,
    _KEY_PROP,
    _ORIGINAL_ENABLED_PROP,
    _ORIGINAL_TOOLTIP_PROP,
    _ORIGINAL_VISIBLE_PROP,
    _PERMISSION_SIGNATURE_PROP,
    _SCANNED_PROP,
    _UI_KEY_PROP,
    _UI_LABEL_PROP,
    _UI_TYPE_PROP,
    _append_denied_tooltip,
    _column_count,
    _is_live_widget,
    _set_table_column_tooltip,
    _stored_or_current_tooltip,
    _strip_denied_tooltip,
    _strip_technical_tooltip,
    _table_column_tooltip,
    _table_header_widget,
    _ui_element_metadata,
    _with_ui_customization_metadata,
)
from ui.ui_customization import (
    apply_control_override,
    apply_table_column_override,
    is_layout_hidden,
    layout_structure,
)


class AutoPermissionBindingMixin:
    """Attach permission metadata and enforce allowed UI state."""

    def _can_apply_cached_permissions(self, root_widget):
        if root_widget is None or not _is_live_widget(root_widget):
            return False
        if self.is_admin():
            return False
        if not bool(root_widget.property(_SCANNED_PROP)):
            return False

        current_signature = self._current_permission_signature()
        previous_signature = str(root_widget.property(_PERMISSION_SIGNATURE_PROP) or "")
        if bool(root_widget.property(_DIRTY_PROP)):
            return (
                bool(root_widget.property(_FAST_REUSE_READY_PROP))
                and previous_signature == current_signature
            )
        return previous_signature != current_signature

    def _apply_cached_permissions(self, root_widget):
        if root_widget is None or not _is_live_widget(root_widget):
            return

        completed = False
        previous_ui_customization = self._active_ui_customization
        self._active_ui_customization = self._load_ui_customization()
        try:
            widgets = [root_widget]
            widgets.extend(root_widget.findChildren(QWidget))
            for widget in widgets:
                self._apply_cached_widget_permissions(widget)
            completed = True
        finally:
            self._active_ui_customization = previous_ui_customization
            if completed and _is_live_widget(root_widget):
                root_widget.setProperty(_DIRTY_PROP, False)
                root_widget.setProperty(
                    _PERMISSION_SIGNATURE_PROP,
                    self._current_permission_signature(),
                )

    def _apply_cached_widget_permissions(self, widget):
        if widget is None or not _is_live_widget(widget):
            return

        key = str(widget.property(_KEY_PROP) or "").strip()
        if key:
            self._apply_permission(widget, key)

        if isinstance(widget, TABLE_TYPES):
            self._apply_cached_table_column_permissions(widget)

        try:
            actions = list(widget.actions())
        except RuntimeError:
            actions = []
        for action in actions:
            key = str(action.property(_KEY_PROP) or "").strip()
            if key:
                self._apply_permission(action, key)

    def _apply_cached_table_column_permissions(self, table):
        header = _table_header_widget(table)
        if header is None:
            return
        column_keys = dict(header.property(_COLUMN_KEYS_PROP) or {})
        for column, key in column_keys.items():
            try:
                self._apply_table_column_permission(table, int(column), str(key))
            except (TypeError, ValueError):
                continue

    def _bind_button(self, button, root_widget):
        if self._should_ignore(button, root_widget):
            return
        record = self._build_record(button, root_widget, owner_widget=button)
        if record:
            self._bind_control(button, record)

    def _bind_widget_actions(self, widget, root_widget):
        for action in list(widget.actions()):
            self._bind_action(action, widget, root_widget)

    def _bind_action(self, action, owner_widget, root_widget):
        if self._should_ignore_action(action, owner_widget):
            return
        record = self._build_record(action, root_widget, owner_widget=owner_widget)
        if record:
            self._bind_control(action, record)

    def _bind_data_container(self, container, root_widget):
        if container.property(_IGNORE_PROP):
            return
        record = self._build_container_record(container, root_widget)
        if not record:
            return

        record = self.registry.stabilize(record)
        if isinstance(container, TABLE_TYPES):
            self.registry.register(record)
        container.setProperty(_AUTO_CONTAINER_KEY_PROP, record["key"])
        container.setProperty(_AUTO_CONTAINER_LABEL_PROP, record["label"])
        self._bind_control(container, record)

    def _bind_table_columns(self, table, root_widget):
        self._install_table_column_scan_hooks(table)

        container_key = table.property(_AUTO_CONTAINER_KEY_PROP)
        if not container_key:
            record = self._build_container_record(table, root_widget)
            if not record:
                return
            record = self.registry.stabilize(record)
            self.registry.register(record)
            container_key = record["key"]
            table.setProperty(_AUTO_CONTAINER_KEY_PROP, container_key)
            table.setProperty(_AUTO_CONTAINER_LABEL_PROP, record["label"])
            self._bind_control(table, record)

        for column in range(_column_count(table)):
            record = self._build_table_column_record(table, int(column), root_widget)
            if record:
                self._bind_table_column(table, int(column), record)

    def _bind_display_label(self, label, root_widget):
        record = self._build_display_record(label, root_widget)
        if not record:
            return
        label.setProperty(_AUTO_DISPLAY_KEY_PROP, record["key"])
        self._bind_control(label, record)

    def _bind_table_column(self, table, column, record):
        record = self.registry.stabilize(record)
        record = _with_ui_customization_metadata(record)
        key = record["key"]
        self._install_table_column_hint(table, column, record)
        self._apply_ui_table_column_customization(table, column, key)
        self.registry.register(record)
        self._apply_table_column_permission(table, column, key)

    def _install_table_column_scan_hooks(self, table):
        try:
            model = table.model() if hasattr(table, "model") else None
        except RuntimeError:
            return
        if model is None:
            return

        model_id = str(id(model))
        if str(table.property(_COLUMN_SCAN_MODEL_ID_PROP) or "") == model_id:
            return

        def schedule_rescan(*_args, table=table):
            try:
                if _is_live_widget(table):
                    self._mark_dirty_and_schedule(table)
            except RuntimeError:
                return

        for signal_name in (
            "columnsInserted",
            "columnsRemoved",
            "headerDataChanged",
            "layoutChanged",
            "modelReset",
        ):
            signal = getattr(model, signal_name, None)
            if signal is None:
                continue
            try:
                signal.connect(schedule_rescan)
            except (TypeError, RuntimeError):
                continue
        table.setProperty(_COLUMN_SCAN_MODEL_ID_PROP, model_id)

    def _apply_table_column_permission(self, table, column, key):
        try:
            denied_columns = dict(table.property(_COLUMN_DENIED_PROP) or {})
            column_key = str(column)
            allowed = self.is_admin() or self.has_permission(key)
            ui_config = self._active_ui_customization or self._load_ui_customization()
            if allowed:
                if denied_columns.pop(column_key, None):
                    if not is_layout_hidden(ui_config, key):
                        table.setColumnHidden(column, False)
                    table.setProperty(_COLUMN_DENIED_PROP, denied_columns)
                return

            table.setColumnHidden(column, True)
            denied_columns[column_key] = True
            table.setProperty(_COLUMN_DENIED_PROP, denied_columns)
        except RuntimeError:
            return

    def _bind_control(self, control, record):
        record = self.registry.stabilize(record)
        record = _with_ui_customization_metadata(record)
        key = record["key"]
        known = self.registry.contains(key)
        static_key = is_static_permission_key(key)
        control.setProperty(_KEY_PROP, key)
        self._install_ui_element_metadata(control, record)
        self._install_technical_key_hint(control, key)
        self._apply_ui_control_customization(control, key)
        if not static_key and (self.is_admin() or known):
            self.registry.register(record)
        if static_key or self.is_admin() or known:
            self._apply_permission(control, key)
        control.setProperty(_BOUND_PROP, True)

    def _install_technical_key_hint(self, control, key):
        if not key or not hasattr(control, "setToolTip"):
            return
        try:
            original = _stored_or_current_tooltip(control)
            control.setProperty(_ORIGINAL_TOOLTIP_PROP, original)
            if control.toolTip() != original:
                control.setToolTip(original)
            if isinstance(control, QAction):
                control.setStatusTip(_strip_technical_tooltip(control.statusTip()))
        except RuntimeError:
            return

    def _install_table_column_hint(self, table, column, record):
        key = record.get("key")
        if not key:
            return
        try:
            header = _table_header_widget(table)
            if header is None:
                return

            column_key = str(column)
            column_keys = dict(header.property(_COLUMN_KEYS_PROP) or {})
            column_tooltips = dict(header.property(_COLUMN_TOOLTIPS_PROP) or {})
            column_metadata = dict(header.property(_COLUMN_METADATA_PROP) or {})
            original = _strip_technical_tooltip(_table_column_tooltip(table, column))

            column_keys[column_key] = key
            column_tooltips[column_key] = original
            column_metadata[column_key] = _ui_element_metadata(record)
            header.setProperty(_COLUMN_KEYS_PROP, column_keys)
            header.setProperty(_COLUMN_TOOLTIPS_PROP, column_tooltips)
            header.setProperty(_COLUMN_METADATA_PROP, column_metadata)
            _set_table_column_tooltip(table, column, original)

            if not header.property(_FILTER_PROP):
                if self._global_app is None:
                    header.installEventFilter(self)
                header.setProperty(_FILTER_PROP, True)
        except RuntimeError:
            return

    def _install_ui_element_metadata(self, control, record):
        try:
            metadata = _ui_element_metadata(record)
            control.setProperty(_UI_KEY_PROP, metadata.get("key"))
            control.setProperty(_UI_LABEL_PROP, metadata.get("label"))
            control.setProperty(_UI_TYPE_PROP, metadata.get("element_type"))
        except RuntimeError:
            return

    def _ui_override_for_key(self, key):
        ui_config = self._active_ui_customization
        if ui_config is None:
            ui_config = self._load_ui_customization()
        overrides = ui_config.get("element_overrides") or {}
        return overrides.get(str(key)) or {}

    def _load_ui_customization(self):
        try:
            return self._ui_customization_provider() or {}
        except Exception:
            return {}

    def _apply_ui_control_customization(self, control, key):
        override = dict(self._ui_override_for_key(key))
        ui_config = self._active_ui_customization or self._load_ui_customization()
        if is_layout_hidden(ui_config, key):
            override["visible"] = False
        apply_control_override(control, override)
        self._apply_layout_zone(control, key, ui_config)

    def _apply_ui_table_column_customization(self, table, column, key):
        override = dict(self._ui_override_for_key(key))
        ui_config = self._active_ui_customization or self._load_ui_customization()
        if is_layout_hidden(ui_config, key):
            override["visible"] = False
        apply_table_column_override(table, column, override)

    def _apply_layout_zone(self, control, key, ui_config):
        try:
            zone = layout_structure(ui_config).get("button_zones", {}).get(str(key), "")
            control.setProperty("ui_action_zone", zone or "")
            control.setProperty("primary", zone == "primary")
            control.setProperty("danger", zone == "danger")
            if hasattr(control, "style"):
                control.style().unpolish(control)
                control.style().polish(control)
        except RuntimeError:
            return

    def _apply_permission(self, control, key):
        allowed = self.is_admin() or self.has_permission(key)
        if allowed:
            self._restore_permission_denial(control, key)
            return

        if self.denied_mode == "disable":
            self._remember_permission_state(control, "disable")
            control.setEnabled(False)
            if hasattr(control, "setToolTip"):
                control.setToolTip(_append_denied_tooltip(control.toolTip()))
        else:
            self._remember_permission_state(control, "hide")
            control.setVisible(False)

    def _remember_permission_state(self, control, state):
        try:
            if control.property(_DENIED_STATE_PROP):
                return
            if isinstance(control, QWidget):
                control.setProperty(_ORIGINAL_VISIBLE_PROP, not control.isHidden())
            elif hasattr(control, "isVisible"):
                control.setProperty(_ORIGINAL_VISIBLE_PROP, bool(control.isVisible()))
            if hasattr(control, "isEnabled"):
                control.setProperty(_ORIGINAL_ENABLED_PROP, bool(control.isEnabled()))
            control.setProperty(_DENIED_STATE_PROP, state)
        except RuntimeError:
            return

    def _restore_permission_denial(self, control, key):
        try:
            state = control.property(_DENIED_STATE_PROP)
            if not state:
                return
            original_visible = control.property(_ORIGINAL_VISIBLE_PROP)
            original_enabled = control.property(_ORIGINAL_ENABLED_PROP)
            ui_config = self._active_ui_customization or self._load_ui_customization()
            if state == "hide" and hasattr(control, "setVisible"):
                if not is_layout_hidden(ui_config, key):
                    control.setVisible(bool(original_visible))
            elif state == "disable" and hasattr(control, "setEnabled"):
                control.setEnabled(bool(original_enabled))
                if hasattr(control, "setToolTip"):
                    control.setToolTip(_strip_denied_tooltip(control.toolTip()))
            control.setProperty(_DENIED_STATE_PROP, "")
        except RuntimeError:
            return
