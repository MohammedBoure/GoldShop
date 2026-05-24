"""Runtime discovery and enforcement for UI-level permissions."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QCursor
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QDialog,
    QGroupBox,
    QHeaderView,
    QLabel,
    QListWidget,
    QMenu,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QTableView,
    QTableWidget,
    QToolButton,
    QToolTip,
    QTreeWidget,
    QVBoxLayout,
    QWidget,
)

from permissions_catalog import get_auto_permissions_registry_path, is_static_permission_key
from ui.ui_customization import (
    apply_control_override,
    apply_table_column_override,
    is_layout_hidden,
    layout_structure,
)
from ui.dialog_theme import apply_dialog_theme

try:
    from PySide6.QtWidgets import QCommandLinkButton

    BUTTON_TYPES = (QPushButton, QToolButton, QCommandLinkButton)
except ImportError:  # pragma: no cover - depends on Qt build
    BUTTON_TYPES = (QPushButton, QToolButton)


LOGGER = logging.getLogger("JEWELLERY_SYS")

_BOUND_PROP = "_auto_permission_bound"
_FILTER_PROP = "_auto_permission_filter_installed"
_IGNORE_PROP = "auto_permission_ignore"
_SCANNED_PROP = "_auto_permission_scanned"
_DIRTY_PROP = "_auto_permission_dirty"
_PERMISSION_SIGNATURE_PROP = "_auto_permission_signature"
_FAST_REUSE_READY_PROP = "_auto_permission_fast_reuse_ready"
_DENIED_STATE_PROP = "_auto_permission_denied_state"
_ORIGINAL_VISIBLE_PROP = "_auto_permission_original_visible"
_ORIGINAL_ENABLED_PROP = "_auto_permission_original_enabled"
_SCOPE_KEY_PROP = "permission_scope_key"
_SCOPE_LABEL_PROP = "permission_scope_label"
_KEY_PROP = "permission_key"
_LABEL_PROP = "permission_label"
_UI_KEY_PROP = "ui_element_key"
_UI_LABEL_PROP = "ui_element_label"
_UI_TYPE_PROP = "ui_element_type"
_AUTO_SCOPE_PREFIX = "auto_scope."
_AUTO_CONTAINER_KEY_PROP = "auto_permission_container_key"
_AUTO_CONTAINER_LABEL_PROP = "auto_permission_container_label"
_AUTO_DISPLAY_KEY_PROP = "auto_permission_display_key"
_ORIGINAL_TOOLTIP_PROP = "auto_permission_original_tooltip"
_COLUMN_KEYS_PROP = "auto_permission_column_keys"
_COLUMN_TOOLTIPS_PROP = "auto_permission_column_tooltips"
_COLUMN_METADATA_PROP = "auto_permission_column_metadata"
_COLUMN_DENIED_PROP = "auto_permission_column_denied"
_TECHNICAL_KEY_LABEL = "Cle technique"
_FINGERPRINTS_FIELD = "identity_fingerprints"
_ALIASES_FIELD = "key_aliases"
_SCAN_DELAY_MS = 80

DATA_CONTAINER_TYPES = (QGroupBox, QTableWidget, QTableView, QTreeWidget, QListWidget)
TABLE_TYPES = (QTableWidget, QTableView, QTreeWidget)
DISPLAY_LABEL_ATTR_PREFIXES = ("lbl_", "label_", "display_", "summary_")


def _fingerprint_from_parts(*parts):
    normalized = [
        re.sub(r"\s+", " ", str(part or "").strip())
        for part in parts
    ]
    if not any(normalized):
        return ""
    return "fp1:" + hashlib.sha1("|".join(normalized).encode("utf-8")).hexdigest()


def _record_identity_fingerprints(record):
    """Build ordered fingerprints used to keep auto-generated keys immutable."""
    record = record or {}
    record_type = str(record.get("record_type") or record.get("control_type") or "")
    control_type = str(record.get("control_type") or record_type)
    parent_key = str(record.get("parent_key") or "")
    scope_module = str(record.get("scope_module") or "")
    scope_class = str(record.get("scope_class") or "")
    object_name = str(record.get("object_name") or "")
    attribute_name = str(record.get("attribute_name") or "")
    context_slug = str(record.get("context_slug") or "")
    source = str(record.get("source") or "")
    label = str(record.get("label") or "")
    column_index = str(record.get("column_index") if record.get("column_index") is not None else "")
    header_label = str(record.get("header_label") or "")

    candidates = []
    if object_name or attribute_name or column_index or header_label:
        candidates.append(
            ("strict", parent_key, record_type, control_type, scope_module, scope_class, object_name, attribute_name, column_index, header_label)
        )

    if object_name:
        candidates.extend([
            ("parent-context-object", parent_key, record_type, context_slug, scope_module, scope_class, object_name),
            ("parent-source-object", parent_key, record_type, source, object_name),
            ("object", record_type, control_type, scope_module, scope_class, object_name),
            ("source-object", record_type, source, object_name),
        ])
    if attribute_name:
        candidates.extend([
            ("parent-context-attr", parent_key, record_type, context_slug, scope_module, scope_class, attribute_name),
            ("parent-source-attr", parent_key, record_type, source, attribute_name),
            ("attribute", record_type, control_type, scope_module, scope_class, attribute_name),
            ("source-attribute", record_type, source, attribute_name),
        ])
    if column_index:
        candidates.extend([
            ("column-index", parent_key, scope_module, scope_class, object_name, attribute_name, column_index),
            ("column-index-unparented", scope_module, scope_class, object_name, attribute_name, column_index),
        ])
    if header_label:
        candidates.append(("column-label", parent_key, scope_module, scope_class, object_name, attribute_name, header_label))
    if label:
        candidates.extend([
            ("parent-context-label", parent_key, record_type, context_slug, label),
            ("source-label", parent_key, record_type, source, label),
        ])

    fingerprints = []
    seen = set()
    for parts in candidates:
        fingerprint = _fingerprint_from_parts(*parts)
        if fingerprint and fingerprint not in seen:
            fingerprints.append(fingerprint)
            seen.add(fingerprint)
    return fingerprints


def _record_with_identity_fingerprints(record):
    record = dict(record or {})
    existing = [
        str(value)
        for value in (record.get(_FINGERPRINTS_FIELD) or [])
        if str(value or "").strip()
    ]
    merged = []
    seen = set()
    for fingerprint in existing + _record_identity_fingerprints(record):
        if fingerprint and fingerprint not in seen:
            merged.append(fingerprint)
            seen.add(fingerprint)
    record[_FINGERPRINTS_FIELD] = merged
    return record


def _merge_registry_record(previous, current, stable_key, alias_key=None):
    merged = dict(previous or {})
    merged.update(dict(current or {}))
    merged["key"] = stable_key

    aliases = [
        str(value)
        for value in (previous or {}).get(_ALIASES_FIELD, [])
        if str(value or "").strip()
    ]
    for value in (current or {}).get(_ALIASES_FIELD, []):
        value = str(value or "").strip()
        if value:
            aliases.append(value)
    if alias_key and alias_key != stable_key:
        aliases.append(str(alias_key))
    aliases = sorted({value for value in aliases if value and value != stable_key})
    if aliases:
        merged[_ALIASES_FIELD] = aliases

    return _record_with_identity_fingerprints(merged)


def set_permission_scope(widget, key, label=None):
    """Attach a permission-tree parent key to a widget subtree."""
    if widget is None:
        return None
    widget.setProperty(_SCOPE_KEY_PROP, key)
    widget.setProperty(_SCOPE_LABEL_PROP, label or key)
    return widget


class AutoPermissionRegistry:
    """Small JSON registry for permissions discovered from live Qt widgets."""

    def __init__(self, path=None):
        self.path = Path(path) if path else get_auto_permissions_registry_path()
        self._data = None
        self._dirty = False

    def load(self):
        if self._data is not None:
            return self._data

        if not self.path.exists():
            self._data = {"version": 1, "permissions": {}}
            return self._data

        try:
            with self.path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as exc:
            LOGGER.warning("Unable to read auto permission registry: %s", exc)
            data = {}

        permissions = data.get("permissions", {})
        if isinstance(permissions, list):
            permissions = {
                item.get("key"): item
                for item in permissions
                if isinstance(item, dict) and item.get("key")
            }
        if not isinstance(permissions, dict):
            permissions = {}
        else:
            cleaned_permissions = {}
            for key, item in permissions.items():
                key = str(key or "").strip()
                if not key or is_static_permission_key(key):
                    continue
                if isinstance(item, dict):
                    previous_item = item
                    item = _record_with_identity_fingerprints(item)
                    if item != previous_item:
                        self._dirty = True
                cleaned_permissions[key] = item
            if len(cleaned_permissions) != len(permissions):
                self._dirty = True
            permissions = cleaned_permissions

        self._data = {"version": 1, "permissions": permissions}
        return self._data

    def save(self):
        data = self.load()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
            with temp_path.open("w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False, sort_keys=True)
            temp_path.replace(self.path)
            return True
        except Exception as exc:
            LOGGER.warning("Unable to write auto permission registry: %s", exc)
            return False

    def flush(self):
        if self._dirty and self.save():
            self._dirty = False

    def register(self, record):
        key = record.get("key")
        if not key:
            return False
        if is_static_permission_key(key):
            return False

        record = _record_with_identity_fingerprints(record)
        data = self.load()
        permissions = data.setdefault("permissions", {})
        previous = permissions.get(key)
        if previous is not None:
            record = _merge_registry_record(previous, record, key)

        if previous == record:
            return True

        permissions[key] = record
        self._dirty = True
        return previous is not None

    def stabilize(self, record):
        """Return record with the first discovered key when identity matches an old record."""
        if not record or is_static_permission_key(record.get("key")):
            return record

        current_key = str(record.get("key") or "").strip()
        if not current_key:
            return record

        record = _record_with_identity_fingerprints(record)
        data = self.load()
        permissions = data.setdefault("permissions", {})

        if current_key in permissions:
            stable_record = _merge_registry_record(permissions.get(current_key), record, current_key)
            if permissions.get(current_key) != stable_record:
                permissions[current_key] = stable_record
                self._dirty = True
            return stable_record

        matched_key = self._match_existing_key(record)
        if matched_key:
            stable_record = _merge_registry_record(
                permissions.get(matched_key),
                record,
                matched_key,
                alias_key=current_key,
            )
            permissions[matched_key] = stable_record
            self._dirty = True
            return stable_record

        return record

    def _match_existing_key(self, record):
        fingerprints = list(record.get(_FINGERPRINTS_FIELD) or [])
        if not fingerprints:
            return ""

        index = {}
        permissions = self.load().get("permissions", {})
        for key, item in permissions.items():
            item_fingerprints = item.get(_FINGERPRINTS_FIELD) or []
            if not item_fingerprints:
                item_fingerprints = _record_identity_fingerprints(item)
            for fingerprint in item_fingerprints:
                index.setdefault(str(fingerprint), set()).add(str(key))

        for fingerprint in fingerprints:
            matches = index.get(str(fingerprint), set())
            if len(matches) == 1:
                return next(iter(matches))
        return ""

    def contains(self, key):
        return key in self.load().get("permissions", {})

    def get(self, key):
        return self.load().get("permissions", {}).get(key)


class TechnicalKeyDialog(QDialog):
    """Small copy-friendly inspector for discovered UI technical keys."""

    def __init__(self, parent=None):
        super().__init__(parent)
        apply_dialog_theme(self, parent, "technicalKeyDialog")
        self._current_context = {}
        self.setWindowTitle("Cle technique")
        self.setMinimumWidth(620)
        self.setWindowModality(Qt.NonModal)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        title = QLabel("Cle technique de l'element")
        title.setStyleSheet("font-size: 15px; font-weight: 700; color: #1f2933;")
        layout.addWidget(title)

        self.txt_key = QPlainTextEdit()
        self.txt_key.setReadOnly(True)
        self.txt_key.setFixedHeight(64)
        self.txt_key.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.txt_key.setStyleSheet(
            "font-family: Consolas, monospace; font-size: 12px; "
            "border: 1px solid #cfd8df; border-radius: 4px; padding: 6px;"
        )
        layout.addWidget(self.txt_key)

        self.txt_details = QPlainTextEdit()
        self.txt_details.setReadOnly(True)
        self.txt_details.setMinimumHeight(150)
        self.txt_details.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.txt_details.setStyleSheet(
            "font-family: Consolas, monospace; font-size: 12px; "
            "border: 1px solid #d9e1e8; border-radius: 4px; padding: 6px;"
        )
        layout.addWidget(self.txt_details)

        buttons = QHBoxLayout()
        buttons.addStretch()
        btn_copy_key = QPushButton("Copier la cle")
        btn_copy_key.clicked.connect(self.copy_key)
        btn_copy_details = QPushButton("Copier details")
        btn_copy_details.clicked.connect(self.copy_details)
        btn_close = QPushButton("Fermer")
        btn_close.clicked.connect(self.close)
        buttons.addWidget(btn_copy_key)
        buttons.addWidget(btn_copy_details)
        buttons.addWidget(btn_close)
        layout.addLayout(buttons)

    def set_context(self, context):
        self._current_context = dict(context or {})
        self.txt_key.setPlainText(str(self._current_context.get("key") or ""))
        self.txt_details.setPlainText(_format_technical_key_details(self._current_context))
        self.txt_key.selectAll()
        self.txt_key.setFocus(Qt.OtherFocusReason)

    def current_key(self):
        return str(self._current_context.get("key") or "")

    def copy_key(self):
        QApplication.clipboard().setText(self.current_key())

    def copy_details(self):
        QApplication.clipboard().setText(self.txt_details.toPlainText())


class AutoPermissionController(QObject):
    """Discover live Qt controls and enforce permissions."""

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

            buttons = [widget for widget in widgets if isinstance(widget, BUTTON_TYPES)]

            for button in buttons:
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
        return not bool(root_widget.property(_SCANNED_PROP)) or bool(root_widget.property(_DIRTY_PROP))

    def _root_needs_permission_work(self, root_widget):
        if root_widget is None or not _is_live_widget(root_widget):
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

    def _bind_button(self, button, root_widget):
        if self._should_ignore(button, root_widget):
            return

        record = self._build_record(button, root_widget, owner_widget=button)
        if not record:
            return

        self._bind_control(button, record)

    def _bind_widget_actions(self, widget, root_widget):
        actions = list(widget.actions())
        for action in actions:
            self._bind_action(action, widget, root_widget)

    def _bind_action(self, action, owner_widget, root_widget):
        if self._should_ignore_action(action, owner_widget):
            return

        record = self._build_record(action, root_widget, owner_widget=owner_widget)
        if not record:
            return

        self._bind_control(action, record)

    def _bind_data_container(self, container, root_widget):
        if container.property(_IGNORE_PROP):
            return

        record = self._build_container_record(container, root_widget)
        if not record:
            return

        record = self.registry.stabilize(record)
        container.setProperty(_AUTO_CONTAINER_KEY_PROP, record["key"])
        container.setProperty(_AUTO_CONTAINER_LABEL_PROP, record["label"])
        self._bind_control(container, record)

    def _bind_table_columns(self, table, root_widget):
        container_key = table.property(_AUTO_CONTAINER_KEY_PROP)
        if not container_key:
            record = self._build_container_record(table, root_widget)
            if not record:
                return
            container_key = record["key"]
            table.setProperty(_AUTO_CONTAINER_KEY_PROP, container_key)
            table.setProperty(_AUTO_CONTAINER_LABEL_PROP, record["label"])

        for column in range(_column_count(table)):
            record = self._build_table_column_record(table, int(column), root_widget)
            if not record:
                continue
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
        known = self.registry.contains(key)
        self._install_table_column_hint(table, column, record)
        self._apply_ui_table_column_customization(table, column, key)
        if self.is_admin() or known:
            self.registry.register(record)
        if self.is_admin() or not known:
            return
        self._apply_table_column_permission(table, column, key)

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

    def _is_data_container(self, widget, root_widget):
        if not isinstance(widget, DATA_CONTAINER_TYPES):
            return False
        if widget.property(_IGNORE_PROP):
            return False
        if self._has_internal_ancestor(widget, root_widget):
            return False
        if isinstance(widget, (QTableWidget, QTableView, QTreeWidget, QListWidget)):
            return True
        return bool(_clean_label(widget.title()) if isinstance(widget, QGroupBox) else False)

    def _is_display_label(self, widget, root_widget):
        if not isinstance(widget, QLabel):
            return False
        if widget.property(_IGNORE_PROP) or self._has_internal_ancestor(widget, root_widget):
            return False
        if isinstance(widget.parentWidget(), QAbstractItemView):
            return False
        attr_name = self._attribute_name_for_widget(widget)
        object_name = widget.objectName().strip()
        if object_name and not object_name.startswith("qt_"):
            return True
        return bool(attr_name and attr_name.startswith(DISPLAY_LABEL_ATTR_PREFIXES))

    def _should_ignore(self, button, root_widget):
        if button.property(_IGNORE_PROP):
            return True
        if button.property("is_vkb"):
            return True
        if button.objectName().strip() in {"ScrollLeftButton", "ScrollRightButton"}:
            return True
        if self._has_internal_ancestor(button, root_widget):
            return True
        text = _clean_label(button.text())
        tooltip = _clean_label(_source_tooltip(button))
        object_name = button.objectName().strip()
        return not (text or tooltip or object_name or self._table_button_context(button))

    def _should_ignore_action(self, action, owner_widget):
        if action.property(_IGNORE_PROP):
            return True
        if action.isSeparator():
            return True
        if owner_widget and self._has_internal_ancestor(owner_widget, None):
            return True
        text = _clean_label(action.text())
        tooltip = _clean_label(_source_tooltip(action))
        object_name = action.objectName().strip()
        return not (text or tooltip or object_name)

    def _has_internal_ancestor(self, widget, root_widget):
        current = widget.parentWidget()
        while current is not None and current is not root_widget:
            if type(current).__name__ in {
                "QTabBar",
                "QScrollBar",
                "VirtualKeyboardDialog",
                "VirtualNumpad",
            }:
                return True
            current = current.parentWidget()
        return False

    def _build_record(self, control, root_widget, owner_widget=None):
        anchor = owner_widget or control
        explicit_key = str(control.property(_KEY_PROP) or "").strip()
        if explicit_key:
            explicit_type = str(control.property(_UI_TYPE_PROP) or "").strip()
            if is_static_permission_key(explicit_key):
                scope_widget, parent_key, parent_label = self._nearest_scope(anchor, root_widget)
                label = self._control_label(control, anchor) or explicit_key
                context_label, context_slug = self._context_for_control(anchor, scope_widget)
                control_type = explicit_type or ("action" if isinstance(control, QAction) else "button")
                return {
                    "key": explicit_key,
                    "label": label,
                    "parent_key": parent_key if parent_key and parent_key != explicit_key else "",
                    "parent_label": parent_label if parent_key and parent_key != explicit_key else "",
                    "context_label": context_label,
                    "context_slug": context_slug,
                    "record_type": control_type,
                    "button_class": type(control).__name__,
                    "control_type": control_type,
                    "scope_class": type(scope_widget).__name__ if scope_widget else "",
                    "scope_module": type(scope_widget).__module__ if scope_widget else "",
                    "object_name": control.objectName().strip(),
                    "auto_scope": False,
                    "permission_target": True,
                    "customizable": True,
                    "source": "Catalogue permissions",
                }
            existing = self.registry.get(explicit_key)
            if existing:
                record = dict(existing)
                label = self._control_label(control, anchor)
                if label:
                    record["label"] = label
                if explicit_type:
                    record["control_type"] = explicit_type
                    record["record_type"] = explicit_type
                return record

            scope_widget, parent_key, parent_label = self._nearest_scope(anchor, root_widget)
            label = self._control_label(control, anchor) or explicit_key
            context_label, context_slug = self._context_for_control(anchor, scope_widget)
            control_type = explicit_type or ("action" if isinstance(control, QAction) else "button")
            return {
                "key": explicit_key,
                "label": label,
                "parent_key": parent_key if parent_key and parent_key != explicit_key else "",
                "parent_label": parent_label if parent_key and parent_key != explicit_key else "",
                "context_label": context_label,
                "context_slug": context_slug,
                "record_type": control_type,
                "button_class": type(control).__name__,
                "control_type": control_type,
                "scope_class": type(scope_widget).__name__ if scope_widget else "",
                "scope_module": type(scope_widget).__module__ if scope_widget else "",
                "object_name": control.objectName().strip(),
                "auto_scope": False,
                "permission_target": True,
                "customizable": True,
                "source": self._source_for_control(anchor),
            }

        container_record = self._nearest_container_record(anchor, root_widget)
        if container_record:
            scope_widget = self._nearest_data_container(anchor, root_widget)
            parent_key = container_record["key"]
            parent_label = container_record["label"]
        else:
            scope_widget, parent_key, parent_label = self._nearest_scope(anchor, root_widget)
        if not parent_key:
            return None

        context_label, context_slug = self._context_for_control(anchor, scope_widget)
        label = self._control_label(control, anchor)
        identity = self._identity_for_control(control, label, anchor)
        identity_slug = _slugify(identity)
        digest = hashlib.sha1(
            "|".join(
                [
                    parent_key,
                    context_slug,
                    type(scope_widget).__name__ if scope_widget else "",
                    type(control).__name__,
                    control.objectName().strip(),
                    identity,
                    self._table_button_context(anchor) or "",
                ]
            ).encode("utf-8")
        ).hexdigest()[:8]

        key_parts = ["auto", parent_key]
        if context_slug:
            key_parts.append(context_slug)
        key_parts.append(f"{identity_slug}_{digest}")

        return {
            "key": ".".join(key_parts),
            "label": label,
            "parent_key": parent_key,
            "parent_label": parent_label,
            "context_label": context_label,
            "context_slug": context_slug,
            "record_type": "action" if isinstance(control, QAction) else "button",
            "button_class": type(control).__name__,
            "control_type": "action" if isinstance(control, QAction) else "button",
            "scope_class": type(scope_widget).__name__ if scope_widget else "",
            "scope_module": type(scope_widget).__module__ if scope_widget else "",
            "object_name": control.objectName().strip(),
            "auto_scope": str(parent_key).startswith(_AUTO_SCOPE_PREFIX),
            "permission_target": True,
            "customizable": True,
            "source": self._source_for_control(anchor),
        }

    def _build_container_record(self, container, root_widget):
        scope_widget, parent_key, parent_label = self._scope_for_container(container, root_widget)
        if not parent_key:
            return None

        label = self._container_label(container, root_widget)
        identity = self._identity_for_widget(container, label, root_widget)
        identity_slug = _slugify(identity)
        digest = hashlib.sha1(
            "|".join(
                [
                    parent_key,
                    type(container).__module__,
                    type(container).__name__,
                    container.objectName().strip(),
                    self._attribute_name_for_widget(container),
                    label,
                    self._source_for_control(container),
                ]
            ).encode("utf-8")
        ).hexdigest()[:8]
        key = f"auto.{parent_key}.container.{identity_slug}_{digest}"
        return {
            "key": key,
            "label": label,
            "parent_key": parent_key,
            "parent_label": parent_label,
            "context_label": self._container_kind_label(container),
            "context_slug": _slugify(self._container_kind_label(container)),
            "record_type": "container",
            "control_type": "data_container",
            "container_class": type(container).__name__,
            "scope_class": type(scope_widget).__name__ if scope_widget else "",
            "scope_module": type(scope_widget).__module__ if scope_widget else "",
            "object_name": container.objectName().strip(),
            "attribute_name": self._attribute_name_for_widget(container),
            "auto_scope": str(parent_key).startswith(_AUTO_SCOPE_PREFIX),
            "permission_target": True,
            "customizable": True,
            "source": self._source_for_control(container),
        }

    def _build_table_column_record(self, table, column, root_widget):
        parent_key = table.property(_AUTO_CONTAINER_KEY_PROP)
        parent_label = table.property(_AUTO_CONTAINER_LABEL_PROP)
        if not parent_key:
            container_record = self._build_container_record(table, root_widget)
            if not container_record:
                return None
            parent_key = container_record["key"]
            parent_label = container_record["label"]

        header_label = _table_header_label(table, column)
        identity = f"{column + 1} {header_label}"
        digest = hashlib.sha1(
            "|".join(
                [
                    str(parent_key),
                    type(table).__module__,
                    type(table).__name__,
                    table.objectName().strip(),
                    self._attribute_name_for_widget(table),
                    str(column),
                    header_label,
                ]
            ).encode("utf-8")
        ).hexdigest()[:8]
        return {
            "key": f"auto.{parent_key}.column.{_slugify(identity)}_{digest}",
            "label": f"Colonne: {header_label}",
            "parent_key": str(parent_key),
            "parent_label": str(parent_label or parent_key),
            "context_label": "Colonnes",
            "context_slug": "columns",
            "record_type": "table_column",
            "control_type": "table_column",
            "column_index": column,
            "header_label": header_label,
            "scope_class": type(table).__name__,
            "scope_module": type(table).__module__,
            "object_name": table.objectName().strip(),
            "attribute_name": self._attribute_name_for_widget(table),
            "permission_target": True,
            "customizable": True,
            "source": self._source_for_control(table),
        }

    def _build_display_record(self, label, root_widget):
        container_record = self._nearest_container_record(label, root_widget)
        if container_record:
            parent_key = container_record["key"]
            parent_label = container_record["label"]
            scope_widget = self._nearest_data_container(label, root_widget)
        else:
            scope_widget, parent_key, parent_label = self._nearest_scope(label, root_widget)
        if not parent_key:
            return None

        attr_name = self._attribute_name_for_widget(label)
        label_text = attr_name and _humanize_ui_name(attr_name)
        label_text = label_text or _clean_label(label.objectName()) or _clean_label(label.text())
        identity = attr_name or label.objectName().strip() or label_text
        digest = hashlib.sha1(
            "|".join(
                [
                    parent_key,
                    type(label).__module__,
                    type(label).__name__,
                    label.objectName().strip(),
                    attr_name,
                    self._source_for_control(label),
                ]
            ).encode("utf-8")
        ).hexdigest()[:8]
        return {
            "key": f"auto.{parent_key}.display.{_slugify(identity)}_{digest}",
            "label": f"Information: {label_text}",
            "parent_key": parent_key,
            "parent_label": parent_label,
            "context_label": "Informations affichees",
            "context_slug": "display_fields",
            "record_type": "display_field",
            "control_type": "display_field",
            "scope_class": type(scope_widget).__name__ if scope_widget else "",
            "scope_module": type(scope_widget).__module__ if scope_widget else "",
            "object_name": label.objectName().strip(),
            "attribute_name": attr_name,
            "permission_target": True,
            "customizable": True,
            "source": self._source_for_control(label),
        }

    def _scope_for_container(self, container, root_widget):
        current = container.parentWidget()
        while current is not None:
            key = current.property(_SCOPE_KEY_PROP)
            if key:
                return current, str(key), str(current.property(_SCOPE_LABEL_PROP) or key)
            if current is root_widget:
                break
            current = current.parentWidget()

        if isinstance(root_widget, QWidget):
            fallback_key = root_widget.property(_SCOPE_KEY_PROP)
            if fallback_key:
                return root_widget, str(fallback_key), str(root_widget.property(_SCOPE_LABEL_PROP) or fallback_key)

        return self._infer_scope(container.parentWidget() or container, root_widget)

    def _nearest_container_record(self, anchor, root_widget):
        container = self._nearest_data_container(anchor, root_widget)
        if container is None:
            return None
        container_key = str(container.property(_AUTO_CONTAINER_KEY_PROP) or "").strip()
        if container_key:
            return {
                "key": container_key,
                "label": str(container.property(_AUTO_CONTAINER_LABEL_PROP) or container_key),
                "record_type": "container",
                "control_type": "data_container",
            }
        return self._build_container_record(container, root_widget)

    def _nearest_data_container(self, anchor, root_widget):
        if isinstance(anchor, QWidget):
            table, _ = _table_and_cell_container(anchor)
            if table is not None and self._is_data_container(table, root_widget):
                return table

        current = anchor if isinstance(anchor, QWidget) else None
        while current is not None:
            if current is not anchor and self._is_data_container(current, root_widget):
                return current
            if current is root_widget:
                break
            current = current.parentWidget()
        return None

    def _container_kind_label(self, container):
        if isinstance(container, TABLE_TYPES):
            return "Tableau de donnees"
        if isinstance(container, QListWidget):
            return "Liste de donnees"
        return "Section de donnees"

    def _container_label(self, container, root_widget):
        if isinstance(container, QGroupBox):
            title = _clean_label(container.title())
            if title:
                return title

        attr_name = self._attribute_name_for_widget(container)
        object_name = container.objectName().strip()
        if attr_name:
            return _humanize_ui_name(attr_name)
        if object_name and not object_name.startswith("qt_"):
            return _humanize_identifier(object_name)

        parent_group = _nearest_parent_group(container, root_widget)
        parent_label = _clean_label(parent_group.title()) if parent_group else ""
        if parent_label:
            return f"{parent_label} - {_humanize_identifier(type(container).__name__)}"
        return _humanize_identifier(type(container).__name__)

    def _identity_for_widget(self, widget, label, root_widget=None):
        attr_name = self._attribute_name_for_widget(widget)
        object_name = widget.objectName().strip()
        if attr_name:
            return attr_name
        if object_name and not object_name.startswith("qt_"):
            return object_name
        return label or type(widget).__name__

    def _attribute_name_for_widget(self, widget):
        current = widget if isinstance(widget, QWidget) else None
        checked = 0
        while current is not None and checked < 12:
            try:
                attributes = vars(current)
            except TypeError:
                attributes = {}
            for name, value in attributes.items():
                if value is widget and not name.startswith("_"):
                    return name
            current = current.parentWidget()
            checked += 1
        return ""

    def _nearest_scope(self, anchor, root_widget):
        current = anchor if isinstance(anchor, QWidget) else None
        fallback_key = root_widget.property(_SCOPE_KEY_PROP) if isinstance(root_widget, QWidget) else None
        fallback_label = root_widget.property(_SCOPE_LABEL_PROP) if isinstance(root_widget, QWidget) else None
        fallback_widget = root_widget

        while current is not None:
            key = current.property(_SCOPE_KEY_PROP)
            if key:
                return current, str(key), str(current.property(_SCOPE_LABEL_PROP) or key)
            if current is root_widget:
                break
            current = current.parentWidget() if isinstance(current, QWidget) else None

        if fallback_key:
            return fallback_widget, str(fallback_key), str(fallback_label or fallback_key)

        return self._infer_scope(anchor, root_widget)

    def _infer_scope(self, anchor, root_widget):
        anchor_widget = anchor if isinstance(anchor, QWidget) else root_widget
        if not isinstance(anchor_widget, QWidget):
            return None, None, None

        scope_widget = self._auto_scope_candidate(anchor_widget, root_widget)
        if scope_widget is None:
            return None, None, None

        parent_key, parent_label = self._auto_scope_identity(scope_widget)
        return scope_widget, parent_key, parent_label

    def _auto_scope_candidate(self, anchor, root_widget):
        top_widget = root_widget if isinstance(root_widget, QWidget) else None
        if top_widget is None:
            try:
                top_widget = anchor.window()
            except RuntimeError:
                top_widget = anchor

        candidates = []
        current = anchor
        while current is not None:
            if self._is_auto_scope_candidate(current):
                candidates.append(current)
            if current is top_widget:
                break
            current = current.parentWidget()

        for candidate in reversed(candidates):
            if type(candidate).__name__ != "MainWindow":
                return candidate
        if candidates:
            return candidates[-1]
        return top_widget or anchor

    def _is_auto_scope_candidate(self, widget):
        class_name = type(widget).__name__
        module = type(widget).__module__ or ""
        if class_name in {"QWidget", "QFrame", "QStackedWidget", "QScrollArea"}:
            return False
        if module.startswith("ui."):
            return True
        if isinstance(widget, (QDialog, QMenu)):
            return True
        return bool(_clean_label(widget.windowTitle()) and widget is widget.window())

    def _auto_scope_identity(self, widget):
        module = type(widget).__module__ or ""
        class_name = type(widget).__name__
        object_name = widget.objectName().strip()
        title = _clean_label(widget.windowTitle())
        tab_label = _tab_label_for_widget(widget)
        label = title or tab_label or object_name or _humanize_identifier(class_name)
        basis = "|".join([module, class_name, object_name, title, tab_label])
        digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:8]
        slug_base = ".".join(part for part in (module, class_name, object_name or title or tab_label) if part)
        key = f"{_AUTO_SCOPE_PREFIX}{_slugify(slug_base)}_{digest}"
        record = {
            "key": key,
            "label": label,
            "parent_key": "",
            "parent_label": "",
            "context_label": "",
            "context_slug": "",
            "record_type": "scope",
            "control_type": "scope",
            "scope_class": class_name,
            "scope_module": module,
            "object_name": object_name,
            "attribute_name": "",
            "permission_target": False,
            "customizable": False,
            "source": self._source_for_control(widget),
        }
        stable_record = self.registry.stabilize(record)
        if self.is_admin() or self.registry.contains(stable_record.get("key")):
            self.registry.register(stable_record)
        return stable_record.get("key", key), stable_record.get("label", label)

    def _context_for_control(self, anchor, scope_widget):
        labels = []
        if scope_widget is not None:
            for tab_widget in scope_widget.findChildren(QTabWidget):
                tab_label = _tab_label_containing(tab_widget, anchor)
                if tab_label:
                    labels.append(tab_label)

        if not labels:
            custom_class = self._nearest_custom_class(anchor, scope_widget)
            if custom_class:
                labels.append(_humanize_identifier(custom_class))

        context_label = " / ".join(labels)
        return context_label, _slugify(context_label) if context_label else ""

    def _nearest_custom_class(self, anchor, scope_widget):
        current = anchor.parentWidget() if isinstance(anchor, QWidget) else None
        while current is not None and current is not scope_widget:
            module = type(current).__module__
            class_name = type(current).__name__
            if module.startswith("ui.") and class_name not in {"QWidget", "QFrame"}:
                return class_name
            current = current.parentWidget()
        return ""

    def _control_label(self, control, anchor=None):
        explicit = control.property(_LABEL_PROP)
        if explicit:
            return _clean_label(str(explicit))

        for value in (
            control.text() if hasattr(control, "text") else "",
            _source_tooltip(control),
            control.accessibleName() if hasattr(control, "accessibleName") else "",
        ):
            cleaned = _clean_label(value)
            if cleaned:
                return cleaned

        attr_name = self._attribute_name_for_widget(anchor) if isinstance(anchor, QWidget) else ""
        if attr_name:
            return _humanize_ui_name(attr_name)

        cleaned_object = _clean_label(control.objectName())
        if cleaned_object:
            return _humanize_ui_name(cleaned_object)

        table_context = self._table_button_context(anchor) if anchor is not None else ""
        if table_context:
            return table_context

        return f"{type(control).__name__} {self._sibling_index(anchor) + 1}"

    def _identity_for_control(self, control, label, anchor=None):
        object_name = control.objectName().strip()
        if object_name and not object_name.startswith("qt_"):
            return object_name

        attr_name = self._attribute_name_for_widget(anchor) if isinstance(anchor, QWidget) else ""
        if attr_name:
            return attr_name

        table_context = self._table_button_context(anchor) if anchor is not None else ""
        if table_context:
            return f"{table_context} {self._sibling_index(anchor) + 1}"

        return label or f"{type(control).__name__} {self._sibling_index(anchor) + 1}"

    def _source_for_control(self, anchor):
        names = []
        current = anchor
        while current is not None:
            class_name = type(current).__name__
            object_name = current.objectName().strip()
            if object_name and not object_name.startswith("qt_"):
                names.append(f"{class_name}#{object_name}")
            elif class_name not in {"QWidget", "QFrame"}:
                names.append(class_name)
            current = current.parentWidget()
        return " > ".join(names[:6])

    def _table_button_context(self, button):
        table, container = _table_and_cell_container(button)
        if not table or not container:
            return ""

        index = table.indexAt(container.pos())
        if not index.isValid():
            return ""

        header_item = table.horizontalHeaderItem(index.column())
        header = _clean_label(header_item.text() if header_item else "")
        header = header or f"Colonne {index.column() + 1}"
        return f"{header} action"

    def _sibling_index(self, widget):
        if widget is None or not isinstance(widget, QWidget):
            return 0
        parent = widget.parentWidget()
        if parent is None:
            return 0
        siblings = [child for child in parent.children() if isinstance(child, type(widget))]
        try:
            return siblings.index(widget)
        except ValueError:
            return 0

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


def _table_and_cell_container(button):
    current = button.parentWidget()
    while current is not None:
        parent = current.parentWidget()
        if parent is not None:
            table = _nearest_parent_table(parent)
            if table is not None and table.indexAt(current.pos()).isValid():
                return table, current
        current = parent
    return None, None


def _nearest_parent_table(widget):
    current = widget
    while current is not None:
        if isinstance(current, QTableWidget):
            return current
        current = current.parentWidget()
    return None


def _nearest_parent_group(widget, root_widget=None):
    current = widget.parentWidget() if isinstance(widget, QWidget) else None
    while current is not None and current is not root_widget:
        if isinstance(current, QGroupBox):
            return current
        current = current.parentWidget()
    return None


def _column_count(table):
    if hasattr(table, "columnCount"):
        try:
            return int(table.columnCount())
        except RuntimeError:
            return 0

    model = table.model() if hasattr(table, "model") else None
    if model is None:
        return 0
    try:
        return int(model.columnCount())
    except RuntimeError:
        return 0


def _table_header_label(table, column):
    if hasattr(table, "horizontalHeaderItem"):
        try:
            item = table.horizontalHeaderItem(column)
            text = _clean_label(item.text() if item else "")
            if text:
                return text
        except RuntimeError:
            pass

    model = table.model() if hasattr(table, "model") else None
    if model is not None:
        try:
            text = _clean_label(model.headerData(column, Qt.Horizontal))
            if text:
                return text
        except RuntimeError:
            pass

    return f"Colonne {column + 1}"


def _table_header_widget(table):
    if isinstance(table, QTreeWidget):
        return table.header()
    if hasattr(table, "horizontalHeader"):
        return table.horizontalHeader()
    return None


def _table_column_tooltip(table, column):
    if isinstance(table, QTableWidget):
        item = table.horizontalHeaderItem(column)
        if item is not None:
            return item.toolTip()

    if isinstance(table, QTreeWidget):
        header_item = table.headerItem()
        if header_item is not None:
            return header_item.toolTip(column)

    model = table.model() if hasattr(table, "model") else None
    if model is not None:
        try:
            return model.headerData(column, Qt.Horizontal, Qt.ToolTipRole) or ""
        except RuntimeError:
            return ""
    return ""


def _set_table_column_tooltip(table, column, tooltip):
    if isinstance(table, QTableWidget):
        item = table.horizontalHeaderItem(column)
        if item is not None:
            item.setToolTip(tooltip)
            return

    if isinstance(table, QTreeWidget):
        header_item = table.headerItem()
        if header_item is not None:
            header_item.setToolTip(column, tooltip)
            return

    model = table.model() if hasattr(table, "model") else None
    if model is not None and hasattr(model, "setHeaderData"):
        try:
            model.setHeaderData(column, Qt.Horizontal, tooltip, Qt.ToolTipRole)
        except TypeError:
            return


def _header_section_at(header, event=None):
    try:
        if event is not None and hasattr(event, "pos"):
            return int(header.logicalIndexAt(event.pos()))
        return int(header.logicalIndexAt(header.mapFromGlobal(QCursor.pos())))
    except RuntimeError:
        return -1


def _header_column_key(header, section):
    if section < 0:
        return ""
    column_keys = header.property(_COLUMN_KEYS_PROP) or {}
    return str(column_keys.get(str(section)) or column_keys.get(section) or "")


def _header_column_tooltip(header, section):
    if section < 0:
        return ""
    column_tooltips = header.property(_COLUMN_TOOLTIPS_PROP) or {}
    return str(column_tooltips.get(str(section)) or column_tooltips.get(section) or "")


def _header_column_metadata(header, section):
    if section < 0:
        return {}
    column_metadata = header.property(_COLUMN_METADATA_PROP) or {}
    return dict(column_metadata.get(str(section)) or column_metadata.get(section) or {})


def _widget_depth(widget):
    depth = 0
    current = widget.parentWidget() if isinstance(widget, QWidget) else None
    while current is not None:
        depth += 1
        current = current.parentWidget()
    return depth


def _tab_label_containing(tab_widget, target):
    for index in range(tab_widget.count()):
        tab_page = tab_widget.widget(index)
        if tab_page is target or tab_page.isAncestorOf(target):
            return _clean_label(tab_widget.tabText(index))
    return ""


def _tab_label_for_widget(widget):
    current = widget.parentWidget() if isinstance(widget, QWidget) else None
    while current is not None:
        if isinstance(current, QTabWidget):
            label = _tab_label_containing(current, widget)
            if label:
                return label
        current = current.parentWidget()
    return ""


def _clean_label(value):
    text = str(value or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&", "")
    text = re.sub(r"[\r\n\t]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _slugify(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    return text or "button"


def _humanize_identifier(value):
    text = re.sub(r"(?<!^)(?=[A-Z])", " ", str(value or ""))
    text = text.replace("_", " ")
    return re.sub(r"\s+", " ", text).strip()


def _humanize_ui_name(value):
    text = str(value or "")
    for prefix in (
        "lbl_",
        "label_",
        "btn_",
        "inp_",
        "cmb_",
        "combo_",
        "chk_",
        "tbl_",
        "table_",
        "tree_",
        "list_",
    ):
        if text.lower().startswith(prefix):
            text = text[len(prefix):]
            break
    humanized = _humanize_identifier(text)
    return humanized.title() if humanized else ""


def _event_key(event):
    try:
        return event.key()
    except AttributeError:
        return None


def _event_is_auto_repeat(event):
    try:
        return bool(event.isAutoRepeat())
    except AttributeError:
        return False


def _event_global_pos(event):
    if event is None:
        return None
    for attr in ("globalPos", "globalPosition"):
        if not hasattr(event, attr):
            continue
        try:
            pos = getattr(event, attr)()
            return pos.toPoint() if hasattr(pos, "toPoint") else pos
        except RuntimeError:
            return None
    return None


def _stored_or_current_tooltip(control):
    original = control.property(_ORIGINAL_TOOLTIP_PROP)
    if original is not None:
        return str(original or "")
    return _strip_technical_tooltip(control.toolTip() if hasattr(control, "toolTip") else "")


def _source_tooltip(control):
    try:
        return _stored_or_current_tooltip(control)
    except RuntimeError:
        return ""


def _strip_technical_tooltip(value):
    text = str(value or "").strip()
    if not text:
        return ""
    pattern = rf"(?is)\s*{re.escape(_TECHNICAL_KEY_LABEL)}\s*:.*$"
    return re.sub(pattern, "", text).strip()


def _technical_tooltip(original, key):
    original = _strip_technical_tooltip(original)
    hint = f"{_TECHNICAL_KEY_LABEL}: {key}"
    if not original:
        return hint
    return f"{original}\n\n{hint}" if original else hint


def _with_ui_customization_metadata(record):
    if not isinstance(record, dict):
        return record
    enriched = dict(record)
    metadata = _ui_element_metadata(enriched)
    enriched["ui_element_key"] = metadata["key"]
    enriched["ui_element_label"] = metadata["label"]
    enriched["ui_element_type"] = metadata["element_type"]
    enriched["ui_customization"] = metadata["customization"]
    return enriched


def _ui_element_metadata(record):
    record = record or {}
    element_type = str(record.get("control_type") or record.get("record_type") or "element")
    can_style = element_type not in {"table_column"}
    can_edit_text = element_type in {"button", "action", "data_container", "display_field"}
    can_layout = element_type in {"button", "data_container", "display_field", "table_column"}
    return {
        "key": str(record.get("key") or ""),
        "label": str(record.get("label") or record.get("key") or ""),
        "element_type": element_type,
        "record_type": str(record.get("record_type") or element_type),
        "parent_key": str(record.get("parent_key") or ""),
        "parent_label": str(record.get("parent_label") or ""),
        "context_label": str(record.get("context_label") or ""),
        "object_name": str(record.get("object_name") or ""),
        "attribute_name": str(record.get("attribute_name") or ""),
        "source": str(record.get("source") or ""),
        "customization": {
            "target": True,
            "can_manage_permission": True,
            "can_manage_visibility": True,
            "can_manage_style": can_style,
            "can_manage_text": can_edit_text,
            "can_manage_layout": can_layout,
            "can_manage_table_column": element_type == "table_column",
        },
    }


def _technical_key_context_payload(key, target, record, original_tooltip="", fallback_label=""):
    record = record or {}
    metadata = _ui_element_metadata(record)
    label = metadata.get("label") or _clean_label(fallback_label) or key
    return {
        "key": str(key or ""),
        "label": label,
        "target": target,
        "tooltip": _strip_technical_tooltip(original_tooltip),
        "metadata": metadata,
        "record": record,
    }


def _format_technical_key_details(context):
    context = context or {}
    metadata = context.get("metadata") or {}
    record = context.get("record") or {}
    customization = metadata.get("customization") or {}
    lines = [
        f"{_TECHNICAL_KEY_LABEL}: {context.get('key') or ''}",
        f"Libelle: {context.get('label') or ''}",
        f"Type: {metadata.get('element_type') or ''}",
        f"Parent: {metadata.get('parent_label') or metadata.get('parent_key') or ''}",
        f"Contexte: {metadata.get('context_label') or ''}",
        f"ObjectName: {metadata.get('object_name') or ''}",
        f"Attribut: {metadata.get('attribute_name') or ''}",
        f"Source: {metadata.get('source') or ''}",
    ]
    tooltip = context.get("tooltip")
    if tooltip:
        lines.append(f"Tooltip original: {tooltip}")
    lines.extend(
        [
            "",
            "Pret pour personnalisation UI:",
            f"- permissions: {customization.get('can_manage_permission', False)}",
            f"- visibilite: {customization.get('can_manage_visibility', False)}",
            f"- style/theme: {customization.get('can_manage_style', False)}",
            f"- texte: {customization.get('can_manage_text', False)}",
            f"- layout: {customization.get('can_manage_layout', False)}",
        ]
    )
    if record.get("header_label"):
        lines.append(f"Colonne: {record.get('header_label')}")
    return "\n".join(lines)


def _append_denied_tooltip(tooltip):
    tooltip = _clean_label(tooltip)
    denied = "Acces refuse par les permissions."
    if denied in tooltip:
        return tooltip
    return f"{tooltip}\n{denied}" if tooltip else denied


def _strip_denied_tooltip(tooltip):
    denied = "Acces refuse par les permissions."
    lines = [
        line
        for line in str(tooltip or "").splitlines()
        if line.strip() != denied
    ]
    return "\n".join(lines).strip()


def _is_live_widget(widget):
    try:
        widget.objectName()
        return True
    except RuntimeError:
        return False
