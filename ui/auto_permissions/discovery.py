"""Widget classification and record construction for automatic permissions."""

from __future__ import annotations

import hashlib

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QGroupBox,
    QLabel,
    QListWidget,
    QMenu,
    QTabWidget,
    QTableView,
    QTableWidget,
    QTreeWidget,
    QWidget,
)

from permissions.catalog import is_static_permission_key
from ui.auto_permissions.registry import _auto_child_key, _is_generated_auto_key
from ui.auto_permissions.support import (
    AUTO_PERMISSION_INTERNAL_CLASSES,
    DATA_CONTAINER_TYPES,
    DISPLAY_LABEL_ATTR_PREFIXES,
    TABLE_TYPES,
    _AUTO_CONTAINER_KEY_PROP,
    _AUTO_CONTAINER_LABEL_PROP,
    _AUTO_SCOPE_PREFIX,
    _IGNORE_PROP,
    _KEY_PROP,
    _LABEL_PROP,
    _SCOPE_KEY_PROP,
    _SCOPE_LABEL_PROP,
    _UI_TYPE_PROP,
    _clean_label,
    _humanize_identifier,
    _humanize_ui_name,
    _nearest_parent_group,
    _slugify,
    _source_tooltip,
    _tab_label_containing,
    _tab_label_for_widget,
    _table_and_cell_container,
    _table_header_label,
)


class AutoPermissionDiscoveryMixin:
    """Discover candidate controls and build stable registry records."""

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
        if _table_and_cell_container(widget)[0] is not None:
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
        if _table_and_cell_container(button)[0] is not None:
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

    def _is_auto_permission_internal_widget(self, widget):
        current = widget if isinstance(widget, QWidget) else None
        while current is not None:
            if type(current).__name__ in AUTO_PERMISSION_INTERNAL_CLASSES:
                return True
            if current.property(_IGNORE_PROP):
                return True
            current = current.parentWidget()
        return False

    def _has_internal_ancestor(self, widget, root_widget):
        current = widget.parentWidget()
        while current is not None and current is not root_widget:
            if type(current).__name__ in {
                "QTabBar",
                "QScrollBar",
                "VirtualKeyboardDialog",
                "VirtualNumpad",
            } or type(current).__name__ in AUTO_PERMISSION_INTERNAL_CLASSES:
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

        key_parts = [parent_key] if _is_generated_auto_key(parent_key) else ["auto", parent_key]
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
        key = _auto_child_key(parent_key, "container", f"{_slugify(identity)}_{digest}")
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

        container_parent_key = ""
        existing_container_record = self.registry.get(str(parent_key))
        if existing_container_record:
            container_parent_key = str(existing_container_record.get("parent_key") or "")
        if not container_parent_key:
            _scope_widget, scope_key, _scope_label = self._scope_for_container(table, root_widget)
            container_parent_key = str(scope_key or "")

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
            "key": _auto_child_key(parent_key, "column", f"{_slugify(identity)}_{digest}"),
            "label": f"Colonne: {header_label}",
            "parent_key": str(parent_key),
            "parent_label": str(parent_label or parent_key),
            "container_parent_key": container_parent_key,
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
            "key": _auto_child_key(parent_key, "display", f"{_slugify(identity)}_{digest}"),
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
        if isinstance(container, TABLE_TYPES):
            label = ""
            if attr_name:
                label = _humanize_ui_name(attr_name)
            elif object_name and not object_name.startswith("qt_"):
                label = _humanize_identifier(object_name)
            else:
                parent_group = _nearest_parent_group(container, root_widget)
                label = _clean_label(parent_group.title()) if parent_group else ""
            if not label or label.lower() in {"table", "tree", "qtablewidget", "qtableview", "qtreewidget"}:
                label = _humanize_identifier(type(container).__name__)
            return f"Tableau: {label}"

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

        while current is not None:
            key = current.property(_SCOPE_KEY_PROP)
            if key:
                return current, str(key), str(current.property(_SCOPE_LABEL_PROP) or key)
            if current is root_widget:
                break
            current = current.parentWidget() if isinstance(current, QWidget) else None

        if fallback_key:
            return root_widget, str(fallback_key), str(fallback_label or fallback_key)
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
