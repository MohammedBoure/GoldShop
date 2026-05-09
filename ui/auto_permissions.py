"""Runtime discovery and enforcement for button-level permissions."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QToolButton,
    QWidget,
)

from permissions_catalog import get_auto_permissions_registry_path

try:
    from PySide6.QtWidgets import QCommandLinkButton

    BUTTON_TYPES = (QPushButton, QToolButton, QCommandLinkButton)
except ImportError:  # pragma: no cover - depends on Qt build
    BUTTON_TYPES = (QPushButton, QToolButton)


LOGGER = logging.getLogger("JEWELLERY_SYS")

_BOUND_PROP = "_auto_permission_bound"
_FILTER_PROP = "_auto_permission_filter_installed"
_IGNORE_PROP = "auto_permission_ignore"
_SCOPE_KEY_PROP = "permission_scope_key"
_SCOPE_LABEL_PROP = "permission_scope_label"
_KEY_PROP = "permission_key"
_LABEL_PROP = "permission_label"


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
        except Exception as exc:
            LOGGER.warning("Unable to write auto permission registry: %s", exc)

    def register(self, record):
        key = record.get("key")
        if not key:
            return

        data = self.load()
        permissions = data.setdefault("permissions", {})
        previous = permissions.get(key)
        if previous == record:
            return

        permissions[key] = record
        self.save()


class AutoPermissionController(QObject):
    """Discover buttons in non-dialog widgets and enforce permissions."""

    def __init__(self, has_permission, is_admin=None, denied_mode="hide", parent=None):
        super().__init__(parent)
        self.has_permission = has_permission
        self.is_admin = is_admin or (lambda: False)
        self.denied_mode = denied_mode
        self.registry = AutoPermissionRegistry()
        self._bound_roots = []

    def bind(self, root_widget, scope_key=None, scope_label=None):
        """Bind discovery/enforcement to a loaded page or tab tree."""
        if root_widget is None:
            return
        if scope_key:
            set_permission_scope(root_widget, scope_key, scope_label)
        self._remember_root(root_widget)
        self._install_filter_tree(root_widget)
        self.scan(root_widget)

    def scan(self, root_widget):
        """Scan a widget subtree now. Safe to call repeatedly."""
        if root_widget is None:
            return
        self._install_filter_tree(root_widget)

        buttons = []
        if isinstance(root_widget, BUTTON_TYPES):
            buttons.append(root_widget)
        buttons.extend(
            widget
            for widget in root_widget.findChildren(QWidget)
            if isinstance(widget, BUTTON_TYPES)
        )

        for button in buttons:
            self._bind_button(button, root_widget)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.ChildAdded and isinstance(obj, QWidget):
            QTimer.singleShot(0, lambda obj=obj: self._safe_scan(self._scan_root_for(obj)))
        return super().eventFilter(obj, event)

    def _safe_scan(self, widget):
        try:
            self.scan(widget)
        except RuntimeError:
            return

    def _install_filter_tree(self, root_widget):
        widgets = [root_widget]
        widgets.extend(root_widget.findChildren(QWidget))
        for widget in widgets:
            if widget.property(_FILTER_PROP):
                continue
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
        for root in list(self._bound_roots):
            if not _is_live_widget(root):
                self._bound_roots.remove(root)
                continue
            if root is widget or root.isAncestorOf(widget):
                return root
        return widget

    def _bind_button(self, button, root_widget):
        if self._should_ignore(button, root_widget):
            return

        record = self._build_record(button, root_widget)
        if not record:
            return

        button.setProperty(_KEY_PROP, record["key"])
        self.registry.register(record)
        self._apply_permission(button, record["key"])
        button.setProperty(_BOUND_PROP, True)

    def _should_ignore(self, button, root_widget):
        if button.property(_IGNORE_PROP):
            return True
        if button.property("is_vkb"):
            return True
        if button.objectName().strip() in {"ScrollLeftButton", "ScrollRightButton"}:
            return True
        if self._has_internal_ancestor(button, root_widget):
            return True
        if self._has_dialog_ancestor(button, root_widget):
            return True
        text = _clean_label(button.text())
        tooltip = _clean_label(button.toolTip())
        object_name = button.objectName().strip()
        return not (text or tooltip or object_name or self._table_button_context(button))

    def _has_internal_ancestor(self, widget, root_widget):
        current = widget.parentWidget()
        while current is not None and current is not root_widget:
            if type(current).__name__ in {"QTabBar", "QScrollBar"}:
                return True
            current = current.parentWidget()
        return False

    def _has_dialog_ancestor(self, widget, root_widget):
        current = widget
        while current is not None and current is not root_widget:
            if isinstance(current, QDialog):
                return True
            current = current.parentWidget()
        return False

    def _build_record(self, button, root_widget):
        scope_widget, parent_key, parent_label = self._nearest_scope(button, root_widget)
        if not parent_key:
            return None

        context_label, context_slug = self._context_for_button(button, scope_widget)
        label = self._button_label(button)
        identity = self._identity_for_button(button, label)
        identity_slug = _slugify(identity)
        digest = hashlib.sha1(
            "|".join(
                [
                    parent_key,
                    context_slug,
                    type(scope_widget).__name__ if scope_widget else "",
                    type(button).__name__,
                    button.objectName().strip(),
                    identity,
                    self._table_button_context(button) or "",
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
            "button_class": type(button).__name__,
            "scope_class": type(scope_widget).__name__ if scope_widget else "",
            "object_name": button.objectName().strip(),
            "source": self._source_for_button(button),
        }

    def _nearest_scope(self, button, root_widget):
        current = button
        fallback_key = root_widget.property(_SCOPE_KEY_PROP)
        fallback_label = root_widget.property(_SCOPE_LABEL_PROP)
        fallback_widget = root_widget

        while current is not None:
            key = current.property(_SCOPE_KEY_PROP)
            if key:
                return current, str(key), str(current.property(_SCOPE_LABEL_PROP) or key)
            if current is root_widget:
                break
            current = current.parentWidget()

        if fallback_key:
            return fallback_widget, str(fallback_key), str(fallback_label or fallback_key)
        return None, None, None

    def _context_for_button(self, button, scope_widget):
        labels = []
        if scope_widget is not None:
            for tab_widget in scope_widget.findChildren(QTabWidget):
                tab_label = _tab_label_containing(tab_widget, button)
                if tab_label:
                    labels.append(tab_label)

        if not labels:
            custom_class = self._nearest_custom_class(button, scope_widget)
            if custom_class:
                labels.append(_humanize_identifier(custom_class))

        context_label = " / ".join(labels)
        return context_label, _slugify(context_label) if context_label else ""

    def _nearest_custom_class(self, button, scope_widget):
        current = button.parentWidget()
        while current is not None and current is not scope_widget:
            module = type(current).__module__
            class_name = type(current).__name__
            if module.startswith("ui.") and class_name not in {"QWidget", "QFrame"}:
                return class_name
            current = current.parentWidget()
        return ""

    def _button_label(self, button):
        explicit = button.property(_LABEL_PROP)
        if explicit:
            return _clean_label(str(explicit))

        for value in (
            button.text(),
            button.toolTip(),
            button.accessibleName(),
            button.objectName(),
        ):
            cleaned = _clean_label(value)
            if cleaned:
                return cleaned

        table_context = self._table_button_context(button)
        if table_context:
            return table_context

        return f"{type(button).__name__} {self._sibling_index(button) + 1}"

    def _identity_for_button(self, button, label):
        object_name = button.objectName().strip()
        if object_name and not object_name.startswith("qt_"):
            return object_name

        table_context = self._table_button_context(button)
        if table_context:
            return f"{table_context} {self._sibling_index(button) + 1}"

        return label or f"{type(button).__name__} {self._sibling_index(button) + 1}"

    def _source_for_button(self, button):
        names = []
        current = button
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
        parent = widget.parentWidget()
        if parent is None:
            return 0
        siblings = [child for child in parent.children() if isinstance(child, type(widget))]
        try:
            return siblings.index(widget)
        except ValueError:
            return 0

    def _apply_permission(self, button, key):
        if self.is_admin():
            return
        if self.has_permission(key):
            return

        if self.denied_mode == "disable":
            button.setEnabled(False)
            button.setToolTip(_append_denied_tooltip(button.toolTip()))
        else:
            button.setVisible(False)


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


def _tab_label_containing(tab_widget, target):
    for index in range(tab_widget.count()):
        tab_page = tab_widget.widget(index)
        if tab_page is target or tab_page.isAncestorOf(target):
            return _clean_label(tab_widget.tabText(index))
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


def _append_denied_tooltip(tooltip):
    tooltip = _clean_label(tooltip)
    denied = "Acces refuse par les permissions."
    return f"{tooltip}\n{denied}" if tooltip else denied


def _is_live_widget(widget):
    try:
        widget.objectName()
        return True
    except RuntimeError:
        return False
