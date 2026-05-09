"""Shared UI customization helpers for themes and discovered UI elements."""

from __future__ import annotations

import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTableWidget, QTreeWidget


DEFAULT_THEME_NAME = "ERP Clair"
_CONTROL_BASE_PROP = "_ui_customization_base_state"
_CONTROL_APPLIED_PROP = "_ui_customization_applied"
_COLUMN_BASE_PROP = "_ui_customization_column_base_state"
_COLUMN_APPLIED_PROP = "_ui_customization_column_applied"

DEFAULT_UI_CUSTOMIZATION = {
    "active_theme": DEFAULT_THEME_NAME,
    "themes": {
        DEFAULT_THEME_NAME: {
            "description": "Theme clair, sobre et dense pour usage ERP.",
            "palette": {
                "primary": "#007572",
                "primary_hover": "#006a67",
                "accent": "#d88a21",
                "background": "#f5f7f9",
                "surface": "#ffffff",
                "surface_alt": "#eef3f7",
                "text": "#1f2933",
                "muted": "#6b7280",
                "border": "#d9e1e8",
                "success": "#1f8f61",
                "danger": "#b42318",
                "sidebar": "#ffffff",
                "selection": "#dff2f1",
            },
            "layout": {
                "font_size": 13,
                "button_height": 32,
                "input_height": 32,
                "table_row_height": 34,
                "radius": 5,
                "spacing": 8,
                "sidebar_full_width": 250,
                "sidebar_compact_width": 70,
                "density": "compact",
            },
        }
    },
    "element_overrides": {},
    "custom_qss": "",
    "active_qss_profile": "",
    "qss_profiles": {},
}


def ensure_ui_customization(config):
    """Ensure config contains the full UI customization shape."""
    ui_config = config.setdefault("ui_customization", {})
    defaults = copy.deepcopy(DEFAULT_UI_CUSTOMIZATION)

    ui_config.setdefault("active_theme", defaults["active_theme"])
    themes = ui_config.setdefault("themes", {})
    if not isinstance(themes, dict):
        themes = {}
        ui_config["themes"] = themes
    if not themes:
        themes.update(defaults["themes"])
    elif DEFAULT_THEME_NAME not in themes:
        themes[DEFAULT_THEME_NAME] = defaults["themes"][DEFAULT_THEME_NAME]

    active = str(ui_config.get("active_theme") or "").strip() or DEFAULT_THEME_NAME
    if active not in themes:
        active = next(iter(themes.keys()), DEFAULT_THEME_NAME)
    ui_config["active_theme"] = active

    for name, theme in list(themes.items()):
        themes[name] = normalize_theme(theme)

    overrides = ui_config.setdefault("element_overrides", {})
    if not isinstance(overrides, dict):
        ui_config["element_overrides"] = {}
    ui_config.setdefault("custom_qss", "")
    if not isinstance(ui_config.get("custom_qss", ""), str):
        ui_config["custom_qss"] = ""

    profiles = ui_config.setdefault("qss_profiles", {})
    if not isinstance(profiles, dict):
        profiles = {}
        ui_config["qss_profiles"] = profiles
    else:
        cleaned_profiles = {}
        for name, qss_text in profiles.items():
            clean_name = str(name or "").strip()
            if not clean_name:
                continue
            cleaned_profiles[clean_name] = qss_text if isinstance(qss_text, str) else str(qss_text or "")
        profiles = cleaned_profiles
        ui_config["qss_profiles"] = profiles

    active_qss_profile = str(ui_config.get("active_qss_profile") or "").strip()
    if active_qss_profile and active_qss_profile not in profiles:
        active_qss_profile = ""
    ui_config["active_qss_profile"] = active_qss_profile
    return ui_config


def normalize_theme(theme):
    base = copy.deepcopy(DEFAULT_UI_CUSTOMIZATION["themes"][DEFAULT_THEME_NAME])
    if isinstance(theme, dict):
        base["description"] = theme.get("description", base["description"])
        base["palette"].update(theme.get("palette") or {})
        base["layout"].update(theme.get("layout") or {})
    return base


def active_theme(ui_config):
    ui_config = ui_config or {}
    themes = ui_config.get("themes") or {}
    name = ui_config.get("active_theme") or DEFAULT_THEME_NAME
    return normalize_theme(themes.get(name) or themes.get(DEFAULT_THEME_NAME) or {})


def build_application_stylesheet(ui_config, zoom_scale=1.0, include_custom=True):
    theme = active_theme(ui_config)
    palette = theme["palette"]
    layout = theme["layout"]
    scale = max(0.5, float(zoom_scale or 1.0))
    font_size = _px(layout.get("font_size", 13), scale)
    button_height = _px(layout.get("button_height", 32), scale)
    input_height = _px(layout.get("input_height", 32), scale)
    row_height = _px(layout.get("table_row_height", 34), scale)
    radius = _px(layout.get("radius", 5), scale)
    spacing = _px(layout.get("spacing", 8), scale)

    stylesheet = f"""
    QMainWindow, QWidget {{
        color: {palette['text']};
        font-size: {font_size}px;
    }}
    QWidget#main_widget, QStackedWidget {{
        background: {palette['background']};
    }}
    QFrame#sidebar_container, QWidget#header_container, QWidget#nav_content {{
        background: {palette['sidebar']};
    }}
    QPushButton {{
        min-height: {button_height}px;
        border: 1px solid {palette['border']};
        border-radius: {radius}px;
        padding: 4px {spacing}px;
        background: {palette['surface']};
        color: {palette['text']};
        font-weight: 600;
    }}
    QPushButton:hover {{
        background: {palette['surface_alt']};
        border-color: {palette['primary']};
    }}
    QPushButton[primary="true"] {{
        background: {palette['primary']};
        color: #ffffff;
        border-color: {palette['primary']};
    }}
    QPushButton[danger="true"] {{
        color: {palette['danger']};
        border-color: {palette['danger']};
    }}
    QPushButton[class="nav_button"] {{
        text-align: left;
        border: none;
        border-radius: {radius}px;
        margin: 2px 8px;
        background: transparent;
    }}
    QPushButton[class="nav_button"]:hover {{
        background: {palette['surface_alt']};
    }}
    QPushButton[class="nav_button"]:checked {{
        background: {palette['selection']};
        color: {palette['primary']};
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        min-height: {input_height}px;
        border: 1px solid {palette['border']};
        border-radius: {radius}px;
        padding: 3px 7px;
        background: {palette['surface']};
        color: {palette['text']};
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
    QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {palette['primary']};
    }}
    QGroupBox {{
        background: {palette['surface']};
        border: 1px solid {palette['border']};
        border-radius: {radius}px;
        margin-top: 12px;
        padding: {spacing}px;
        font-weight: 700;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 4px;
        color: {palette['text']};
    }}
    QTableWidget, QTreeWidget, QListWidget {{
        background: {palette['surface']};
        alternate-background-color: {palette['background']};
        border: 1px solid {palette['border']};
        border-radius: {radius}px;
        selection-background-color: {palette['selection']};
        selection-color: {palette['text']};
        gridline-color: {palette['border']};
    }}
    QTableView::item, QTableWidget::item, QTreeWidget::item {{
        min-height: {row_height}px;
    }}
    QHeaderView::section {{
        background: {palette['surface_alt']};
        color: {palette['text']};
        border: none;
        border-right: 1px solid {palette['border']};
        padding: 6px;
        font-weight: 700;
    }}
    QTabWidget::pane {{
        border: 1px solid {palette['border']};
        background: {palette['surface']};
        border-radius: {radius}px;
    }}
    QTabBar::tab {{
        background: {palette['surface_alt']};
        color: {palette['text']};
        padding: 8px 14px;
        margin-right: 2px;
        border-top-left-radius: {radius}px;
        border-top-right-radius: {radius}px;
    }}
    QTabBar::tab:selected {{
        background: {palette['surface']};
        color: {palette['primary']};
        border-top: 2px solid {palette['primary']};
        font-weight: 700;
    }}
    """
    if include_custom:
        custom_qss = str((ui_config or {}).get("custom_qss") or "").strip()
        if custom_qss:
            stylesheet = f"{stylesheet}\n\n/* User custom QSS */\n{custom_qss}"
    return stylesheet


def apply_control_override(control, override):
    if not isinstance(override, dict):
        return

    try:
        if not override:
            if control.property(_CONTROL_APPLIED_PROP):
                _restore_control_state(control)
                control.setProperty(_CONTROL_APPLIED_PROP, False)
            return

        _ensure_control_base_state(control)

        if "visible" in override:
            control.setVisible(bool(override.get("visible")))
        else:
            _restore_control_field(control, "visible")

        if "enabled" in override:
            control.setEnabled(bool(override.get("enabled")))
        else:
            _restore_control_field(control, "enabled")

        text = str(override.get("text") or "").strip()
        if text and hasattr(control, "setText"):
            control.setText(text)
        elif hasattr(control, "setText"):
            _restore_control_field(control, "text")

        tooltip = str(override.get("tooltip") or "").strip()
        if tooltip and hasattr(control, "setToolTip"):
            control.setToolTip(tooltip)
        elif hasattr(control, "setToolTip"):
            _restore_control_field(control, "tooltip")

        _restore_control_field(control, "minimum_width")
        _restore_control_field(control, "minimum_height")
        _restore_control_field(control, "style_sheet")

        control.setProperty(_CONTROL_APPLIED_PROP, True)
    except RuntimeError:
        return


def apply_table_column_override(table, column, override):
    if not isinstance(override, dict):
        return
    try:
        if not override:
            if _column_applied(table, column):
                _restore_column_state(table, column)
                _set_column_applied(table, column, False)
            return

        _ensure_column_base_state(table, column)

        if "visible" in override:
            table.setColumnHidden(column, not bool(override.get("visible")))
        else:
            _restore_column_field(table, column, "hidden")

        _restore_column_field(table, column, "width")

        label = str(override.get("text") or "").strip()
        if label:
            _set_header_label(table, column, label)
        else:
            _restore_column_field(table, column, "label")

        _set_column_applied(table, column, True)
    except RuntimeError:
        return


def _ensure_control_base_state(control):
    if control.property(_CONTROL_BASE_PROP):
        return
    base = {}
    if hasattr(control, "isVisible"):
        base["visible"] = control.isVisible()
    if hasattr(control, "isEnabled"):
        base["enabled"] = control.isEnabled()
    if hasattr(control, "text"):
        base["text"] = control.text()
    if hasattr(control, "toolTip"):
        base["tooltip"] = control.toolTip()
    if hasattr(control, "minimumWidth"):
        base["minimum_width"] = control.minimumWidth()
    if hasattr(control, "minimumHeight"):
        base["minimum_height"] = control.minimumHeight()
    if hasattr(control, "styleSheet"):
        base["style_sheet"] = control.styleSheet()
    control.setProperty(_CONTROL_BASE_PROP, base)


def _restore_control_state(control):
    for field in ("visible", "enabled", "text", "tooltip", "minimum_width", "minimum_height", "style_sheet"):
        _restore_control_field(control, field)


def _restore_control_field(control, field):
    base = control.property(_CONTROL_BASE_PROP) or {}
    if field not in base:
        return
    value = base[field]
    if field == "visible" and hasattr(control, "setVisible"):
        control.setVisible(bool(value))
    elif field == "enabled" and hasattr(control, "setEnabled"):
        control.setEnabled(bool(value))
    elif field == "text" and hasattr(control, "setText"):
        control.setText(str(value))
    elif field == "tooltip" and hasattr(control, "setToolTip"):
        control.setToolTip(str(value))
    elif field == "minimum_width" and hasattr(control, "setMinimumWidth"):
        control.setMinimumWidth(int(value))
    elif field == "minimum_height" and hasattr(control, "setMinimumHeight"):
        control.setMinimumHeight(int(value))
    elif field == "style_sheet" and hasattr(control, "setStyleSheet"):
        control.setStyleSheet(str(value))


def _ensure_column_base_state(table, column):
    column_key = str(column)
    base_map = dict(table.property(_COLUMN_BASE_PROP) or {})
    if column_key in base_map:
        return
    base_map[column_key] = {
        "hidden": table.isColumnHidden(column) if hasattr(table, "isColumnHidden") else False,
        "width": table.columnWidth(column) if hasattr(table, "columnWidth") else 0,
        "label": _header_label(table, column),
    }
    table.setProperty(_COLUMN_BASE_PROP, base_map)


def _restore_column_state(table, column):
    for field in ("hidden", "width", "label"):
        _restore_column_field(table, column, field)


def _restore_column_field(table, column, field):
    base_map = table.property(_COLUMN_BASE_PROP) or {}
    state = base_map.get(str(column)) or {}
    if field not in state:
        return
    value = state[field]
    if field == "hidden" and hasattr(table, "setColumnHidden"):
        table.setColumnHidden(column, bool(value))
    elif field == "width" and int(value) > 0 and hasattr(table, "setColumnWidth"):
        table.setColumnWidth(column, int(value))
    elif field == "label":
        _set_header_label(table, column, str(value))


def _column_applied(table, column):
    applied = table.property(_COLUMN_APPLIED_PROP) or {}
    return bool(applied.get(str(column)))


def _set_column_applied(table, column, value):
    applied = dict(table.property(_COLUMN_APPLIED_PROP) or {})
    applied[str(column)] = bool(value)
    table.setProperty(_COLUMN_APPLIED_PROP, applied)


def _set_header_label(table, column, label):
    if isinstance(table, QTableWidget):
        item = table.horizontalHeaderItem(column)
        if item is not None:
            item.setText(label)
            return
    if isinstance(table, QTreeWidget):
        item = table.headerItem()
        if item is not None:
            item.setText(column, label)
            return
    model = table.model() if hasattr(table, "model") else None
    if model is not None and hasattr(model, "setHeaderData"):
        model.setHeaderData(column, Qt.Horizontal, label)


def _header_label(table, column):
    if isinstance(table, QTableWidget):
        item = table.horizontalHeaderItem(column)
        if item is not None:
            return item.text()
    if isinstance(table, QTreeWidget):
        item = table.headerItem()
        if item is not None:
            return item.text(column)
    model = table.model() if hasattr(table, "model") else None
    if model is not None and hasattr(model, "headerData"):
        value = model.headerData(column, Qt.Horizontal)
        return "" if value is None else str(value)
    return ""


def _px(value, scale):
    return max(1, int(float(value) * scale))
