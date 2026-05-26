"""Runtime discovery and enforcement coordinator for UI-level permissions."""

from __future__ import annotations

import logging

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QHeaderView, QToolTip, QWidget

from ui.auto_permissions.binding import AutoPermissionBindingMixin
from ui.auto_permissions.dialog import TechnicalKeyDialog
from ui.auto_permissions.discovery import AutoPermissionDiscoveryMixin
from ui.auto_permissions.registry import AutoPermissionRegistry
from ui.auto_permissions.support import (
    BUTTON_TYPES,
    TABLE_TYPES,
    _DIRTY_PROP,
    _FAST_REUSE_READY_PROP,
    _FILTER_PROP,
    _IGNORE_PROP,
    _KEY_PROP,
    _LABEL_PROP,
    _PERMISSION_SIGNATURE_PROP,
    _SCAN_DELAY_MS,
    _SCANNED_PROP,
    _event_is_auto_repeat,
    _event_key,
    _header_column_key,
    _header_column_metadata,
    _header_column_tooltip,
    _header_section_at,
    _is_live_widget,
    _source_tooltip,
    _technical_key_context_payload,
    _widget_depth,
    set_permission_scope,
)


LOGGER = logging.getLogger("JEWELLERY_SYS")

__all__ = [
    "AutoPermissionController",
    "AutoPermissionRegistry",
    "TABLE_TYPES",
    "TechnicalKeyDialog",
    "set_permission_scope",
]


class AutoPermissionController(
    AutoPermissionBindingMixin,
    AutoPermissionDiscoveryMixin,
    QObject,
):
    """Coordinate scanning, technical inspection, discovery and enforcement."""

    def __init__(
        self,
        has_permission,
        is_admin=None,
        denied_mode="hide",
        parent=None,
        permission_signature_provider=None,
    ):
        super().__init__(parent)
        self.has_permission = has_permission
        self.is_admin = is_admin or (lambda: False)
        self.denied_mode = denied_mode
        self.permission_signature_provider = (
            permission_signature_provider if callable(permission_signature_provider) else None
        )
        self.registry = AutoPermissionRegistry()
        self._bound_roots = []
        self._global_app = None
        self._pending_scan_ids = set()
        self._technical_key_dialog = None
        self._ui_customization_provider = lambda: {}
        self._active_ui_customization = None

    def set_ui_customization_provider(self, provider):
        self._ui_customization_provider = provider if callable(provider) else (lambda: {})

    def install_global(self, app=None, root_widget=None):
        """Install application-wide discovery for widgets/actions created later."""
        app = app or QApplication.instance()
        if app is None:
            return

        if self._global_app is not app:
            if self._global_app is not None:
                try:
                    self._global_app.removeEventFilter(self)
                except RuntimeError:
                    pass
            app.installEventFilter(self)
            self._global_app = app

        if root_widget is not None:
            self._remember_root(root_widget)
            self._install_filter_tree(root_widget)
            self._schedule_scan(root_widget)

        try:
            widgets = list(app.allWidgets())
        except RuntimeError:
            widgets = []

        for widget in widgets:
            root = self._scan_root_for(widget)
            if self._root_needs_permission_work(root):
                self._schedule_scan(root)

    def bind(self, root_widget, scope_key=None, scope_label=None):
        """Bind discovery/enforcement to a loaded page or tab tree."""
        if root_widget is None:
            return
        if self._is_auto_permission_internal_widget(root_widget):
            root_widget.setProperty(_IGNORE_PROP, True)
            return
        if scope_key:
            set_permission_scope(root_widget, scope_key, scope_label)
        self._remember_root(root_widget)
        self._install_filter_tree(root_widget)
        root_widget.setProperty(_DIRTY_PROP, True)
        self.scan(root_widget)
        root_widget.setProperty(_FAST_REUSE_READY_PROP, False)

    def scan_if_needed(self, root_widget):
        """Schedule permission work only when discovery or application state changed."""
        if self._root_needs_permission_work(root_widget):
            self._schedule_scan(root_widget)

    def scan(self, root_widget):
        """Scan a widget subtree now. Safe to call repeatedly."""
        if root_widget is None or not _is_live_widget(root_widget):
            return
        if self._is_auto_permission_internal_widget(root_widget):
            root_widget.setProperty(_IGNORE_PROP, True)
            return

        completed = False
        previous_ui_customization = self._active_ui_customization
        self._active_ui_customization = self._load_ui_customization()
        try:
            self._install_filter_tree(root_widget)

            widgets = [root_widget]
            widgets.extend(root_widget.findChildren(QWidget))
            containers = [
                widget
                for widget in widgets
                if self._is_data_container(widget, root_widget)
            ]
            containers.sort(key=lambda widget: _widget_depth(widget))

            for container in containers:
                self._bind_data_container(container, root_widget)
            for table in containers:
                if isinstance(table, TABLE_TYPES):
                    self._bind_table_columns(table, root_widget)
            for widget in widgets:
                if self._is_display_label(widget, root_widget):
                    self._bind_display_label(widget, root_widget)
            for button in [widget for widget in widgets if isinstance(widget, BUTTON_TYPES)]:
                self._bind_button(button, root_widget)
            for widget in widgets:
                self._bind_widget_actions(widget, root_widget)
            completed = True
        finally:
            self._active_ui_customization = previous_ui_customization
            self.registry.flush()
            if completed and _is_live_widget(root_widget):
                root_widget.setProperty(_SCANNED_PROP, True)
                root_widget.setProperty(_DIRTY_PROP, False)
                root_widget.setProperty(
                    _PERMISSION_SIGNATURE_PROP,
                    self._current_permission_signature(),
                )
                root_widget.setProperty(_FAST_REUSE_READY_PROP, True)

    def eventFilter(self, obj, event):
        event_type = event.type()
        if event_type == QEvent.KeyPress and _event_key(event) == Qt.Key_Alt:
            if not _event_is_auto_repeat(event):
                self._open_technical_key_dialog_under_cursor(force=True)
        elif event_type == QEvent.KeyRelease and _event_key(event) == Qt.Key_Alt:
            QToolTip.hideText()
        elif event_type == QEvent.Leave and isinstance(obj, QWidget):
            QToolTip.hideText()
        elif isinstance(obj, QWidget) and event_type == QEvent.Show:
            root = self._scan_root_for(obj)
            if self._root_needs_permission_work(root):
                self._schedule_scan(root)
        elif (
            isinstance(obj, QWidget)
            and obj.property(_FILTER_PROP)
            and event_type in (QEvent.ChildAdded, QEvent.ActionAdded)
        ):
            self._mark_dirty_and_schedule(obj)
        return super().eventFilter(obj, event)

    def _mark_dirty_and_schedule(self, widget):
        root = self._scan_root_for(widget)
        if root is None or not _is_live_widget(root):
            return
        root.setProperty(_DIRTY_PROP, True)
        self._schedule_scan(root)

    def _root_needs_scan(self, root_widget):
        if root_widget is None or not _is_live_widget(root_widget):
            return False
        if self._is_auto_permission_internal_widget(root_widget):
            return False
        return not bool(root_widget.property(_SCANNED_PROP)) or bool(root_widget.property(_DIRTY_PROP))

    def _root_needs_permission_work(self, root_widget):
        if root_widget is None or not _is_live_widget(root_widget):
            return False
        if self._is_auto_permission_internal_widget(root_widget):
            return False
        if self._root_needs_scan(root_widget):
            return True
        return self._permission_signature_changed(root_widget)

    def _permission_signature_changed(self, root_widget):
        if root_widget is None or not _is_live_widget(root_widget):
            return False
        if not bool(root_widget.property(_SCANNED_PROP)):
            return False
        return str(root_widget.property(_PERMISSION_SIGNATURE_PROP) or "") != (
            self._current_permission_signature()
        )

    def _current_permission_signature(self):
        if self.permission_signature_provider is not None:
            try:
                signature = self.permission_signature_provider()
                if signature is not None:
                    return str(signature)
            except Exception:
                LOGGER.debug("Unable to build permission signature", exc_info=True)
        try:
            return "admin" if self.is_admin() else "runtime-user"
        except Exception:
            return "runtime-user"

    def _open_technical_key_dialog_under_cursor(self, force=False):
        if not force and not self._alt_modifier_active():
            return False
        widget = QApplication.widgetAt(QCursor.pos())
        if widget is None:
            return False
        return self._open_technical_key_dialog(widget, force=force)

    def _open_technical_key_dialog(self, widget, event=None, force=False):
        if not force and not self._alt_modifier_active():
            return False

        context = self._technical_key_context(widget, event)
        if context is None:
            return False

        dialog = self._ensure_technical_key_dialog(context.get("target"))
        if dialog.isVisible() and dialog.current_key() == context.get("key"):
            dialog.raise_()
            dialog.activateWindow()
            return True

        dialog.set_context(context)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        if event is not None and hasattr(event, "accept"):
            event.accept()
        return True

    def _technical_key_context(self, widget, event=None):
        current = widget if isinstance(widget, QWidget) else None
        while current is not None:
            if isinstance(current, QHeaderView):
                section = _header_section_at(current, event)
                key = _header_column_key(current, section)
                if key:
                    record = self.registry.get(key) or _header_column_metadata(current, section)
                    return _technical_key_context_payload(
                        key=key,
                        target=current,
                        record=record,
                        original_tooltip=_header_column_tooltip(current, section),
                        fallback_label=f"Colonne {section + 1}",
                    )

            key = current.property(_KEY_PROP)
            if key:
                record = self.registry.get(str(key)) or {}
                return _technical_key_context_payload(
                    key=str(key),
                    target=current,
                    record=record,
                    original_tooltip=_source_tooltip(current),
                    fallback_label=current.property(_LABEL_PROP) or current.objectName(),
                )
            current = current.parentWidget()
        return None

    def _ensure_technical_key_dialog(self, target):
        try:
            if self._technical_key_dialog is not None:
                self._technical_key_dialog.windowTitle()
                return self._technical_key_dialog
        except RuntimeError:
            self._technical_key_dialog = None

        parent = target.window() if isinstance(target, QWidget) else None
        self._technical_key_dialog = TechnicalKeyDialog(parent)
        return self._technical_key_dialog

    def _alt_modifier_active(self):
        return bool(QApplication.keyboardModifiers() & Qt.AltModifier)

    def _schedule_scan(self, widget):
        if widget is None or not _is_live_widget(widget):
            return

        marker = id(widget)
        if marker in self._pending_scan_ids:
            return
        self._pending_scan_ids.add(marker)
        QTimer.singleShot(
            _SCAN_DELAY_MS,
            lambda widget=widget, marker=marker: self._run_scheduled_scan(widget, marker),
        )

    def _run_scheduled_scan(self, widget, marker):
        self._pending_scan_ids.discard(marker)
        self._safe_scan(widget)

    def _safe_scan(self, widget):
        try:
            if self._can_apply_cached_permissions(widget):
                self._apply_cached_permissions(widget)
            else:
                self.scan(widget)
        except RuntimeError:
            return

    def _install_filter_tree(self, root_widget):
        widgets = [root_widget]
        widgets.extend(root_widget.findChildren(QWidget))
        for widget in widgets:
            if widget.property(_FILTER_PROP):
                continue
            if self._global_app is None:
                widget.installEventFilter(self)
            widget.setProperty(_FILTER_PROP, True)

    def _remember_root(self, root_widget):
        self._bound_roots = [
            root
            for root in self._bound_roots
            if root is not root_widget and _is_live_widget(root)
        ]
        self._bound_roots.append(root_widget)

    def _scan_root_for(self, widget):
        if not isinstance(widget, QWidget):
            return None

        for root in list(reversed(self._bound_roots)):
            if not _is_live_widget(root):
                self._bound_roots.remove(root)
                continue
            if root is widget or root.isAncestorOf(widget):
                return root

        try:
            window = widget.window()
        except RuntimeError:
            return widget
        return window or widget
