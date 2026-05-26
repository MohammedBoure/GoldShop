"""Shared Qt constants and utility functions for automatic permissions."""

from __future__ import annotations

import re
import unicodedata

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QGroupBox,
    QListWidget,
    QPushButton,
    QTabWidget,
    QTableView,
    QTableWidget,
    QToolButton,
    QTreeWidget,
    QWidget,
)

try:
    from PySide6.QtWidgets import QCommandLinkButton

    BUTTON_TYPES = (QPushButton, QToolButton, QCommandLinkButton)
except ImportError:  # pragma: no cover - depends on Qt build
    BUTTON_TYPES = (QPushButton, QToolButton)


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
_COLUMN_SCAN_MODEL_ID_PROP = "auto_permission_column_scan_model_id"
_TECHNICAL_KEY_LABEL = "Cle technique"
_SCAN_DELAY_MS = 80

DATA_CONTAINER_TYPES = (QGroupBox, QTableWidget, QTableView, QTreeWidget, QListWidget)
TABLE_TYPES = (QTableWidget, QTableView, QTreeWidget)
DISPLAY_LABEL_ATTR_PREFIXES = ("lbl_", "label_", "display_", "summary_")
AUTO_PERMISSION_INTERNAL_CLASSES = {
    "InterfaceCustomizationTab",
    "PermissionProfileDialog",
    "PermissionsTreeDialog",
    "StructureDesignerDialog",
    "TechnicalKeyDialog",
    "UsersManagementView",
}


def set_permission_scope(widget, key, label=None):
    """Attach a permission-tree parent key to a widget subtree."""
    if widget is None:
        return None
    widget.setProperty(_SCOPE_KEY_PROP, key)
    widget.setProperty(_SCOPE_LABEL_PROP, label or key)
    return widget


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
            if item.toolTip() != tooltip:
                item.setToolTip(tooltip)
            return

    if isinstance(table, QTreeWidget):
        header_item = table.headerItem()
        if header_item is not None:
            if header_item.toolTip(column) != tooltip:
                header_item.setToolTip(column, tooltip)
            return

    model = table.model() if hasattr(table, "model") else None
    if model is not None and hasattr(model, "setHeaderData"):
        try:
            current = model.headerData(column, Qt.Horizontal, Qt.ToolTipRole)
            if current != tooltip:
                model.setHeaderData(column, Qt.Horizontal, tooltip, Qt.ToolTipRole)
        except (TypeError, RuntimeError):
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
    return f"{original}\n\n{hint}"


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
