# ui/main_window.py

import os
import sys
import re
import json
import logging
import copy
import hashlib
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                               QStackedWidget, QLabel, QPushButton, QFrame, QButtonGroup, 
                               QTabWidget, QMessageBox, QScrollArea, QDialog, QGridLayout, QSizePolicy,
                               QScroller) 
from PySide6.QtCore import Qt, QDate, QSize, QPropertyAnimation, QEasingCurve, QTimer
from PySide6.QtGui import QPixmap, QIcon
import qtawesome as qta

from database import active_user_id
from permissions_catalog import expand_permission_keys
from ui.auto_permissions import AutoPermissionController, set_permission_scope
from ui.dialog_theme import apply_dialog_theme
from ui.deferred_loading import (
    SCHEDULED_REFRESH_PROP,
    has_deferred_initial_load,
    is_live_widget,
)
from ui.ui_customization import (
    DEFAULT_SIDEBAR_ITEMS,
    active_theme,
    build_application_stylesheet,
    ensure_ui_customization,
    is_layout_hidden,
    layout_structure,
)

PAGE_REFRESH_DELAY_MS = 70
PAGE_BUILD_DELAY_MS = 15

def get_resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

class ToolsDialog(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setWindowTitle("Outils & Calculs")
        self.setFixedSize(600, 350)
        self.setStyleSheet("QDialog { background-color: #ecf0f1; }")
        self.init_ui()

    def init_ui(self):
        layout = QGridLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        btn_style = """
            QPushButton { 
                background-color: white; border: 2px solid #bdc3c7; border-radius: 10px; 
                font-size: 16px; font-weight: bold; color: #2c3e50; padding: 15px; text-align: left;
            }
            QPushButton:hover { background-color: #3498db; color: white; border: 2px solid #2980b9; }
        """

        tools = [
            ("Calculatrice Or", "fa5s.calculator", 'tool_calculator', self.main_window.open_calculator),
            ("Contrôle Caisse", "fa5s.clipboard-list", 'tool_audit', self.main_window.open_global_audit),
            ("Calculateur Zakat", "fa5s.hand-holding-heart", 'tool_zakat', self.main_window.open_zakat),
            ("Marché (Devises)", "fa5s.globe-africa", 'tool_market_prices', self.main_window.open_market_tool),
            ("Clavier Virtuel", "fa5s.keyboard", 'tool_calculator', self.main_window.open_keyboard),
            ("Pavé Numérique", "fa5s.th", 'tool_calculator', self.main_window.open_numpad) 
        ]

        row, col = 0, 0
        for title, icon, perm_key, action in tools:
            if self.main_window.has_permission(perm_key):
                btn = QPushButton(f"  {title}")
                btn.setIcon(qta.icon(icon, color="#34495e"))
                btn.setIconSize(QSize(30, 30))
                btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
                btn.setStyleSheet(btn_style)
                btn.clicked.connect(self.wrap_action(action))
                layout.addWidget(btn, row, col)
                col += 1
                if col > 1:
                    col = 0
                    row += 1
        
        btn_close = QPushButton(" Fermer")
        btn_close.setIcon(qta.icon("fa5s.times", color="white"))
        btn_close.setStyleSheet("background-color: #e74c3c; color: white; font-weight: bold; font-size: 16px; border-radius: 10px; padding: 10px;")
        btn_close.clicked.connect(self.reject)
        layout.addWidget(btn_close, row + 1, 0, 1, 2)



    def wrap_action(self, action):
        def wrapper():
            self.accept()
            action()
        return wrapper


class MainWindow(QMainWindow):
    def __init__(self, data_manager, current_user): 
        super().__init__()
        self.data_manager = data_manager
        self.current_user = current_user 

        active_user_id.set(self.current_user['id'])

        # --- 1. تهيئة الصلاحيات ---
        self.user_permissions = self._parse_permissions()
        self.user_permissions_set = set(self.user_permissions)
        self._permission_source_token = self._current_permission_source_token()
        self._permission_signature_cache = None
        self._skip_exit_confirmation = False
        self.auto_permissions = AutoPermissionController(
            self.has_permission,
            is_admin=self._is_admin_user,
            permission_signature_provider=self._permission_signature,
            parent=self,
        )

        self.config_file = "config.json"
        self._ui_customization_cache = None
        self._ui_customization_cache_mtime = None
        self.auto_permissions.set_ui_customization_provider(self.get_ui_customization_config)
        
        # إعدادات الزووم
        self.zoom_scale = 1.0 
        self.load_saved_zoom()

        self.base_sidebar_full = 250
        self.base_sidebar_compact = 70

        self.loaded_pages = {} 
        self.is_sidebar_expanded = True
        
        self.sidebar_full_width = int(self.base_sidebar_full * self.zoom_scale)
        self.sidebar_compact_width = int(self.base_sidebar_compact * self.zoom_scale)
        self.button_texts = {} 

        role_display = current_user.get('role', 'User')
        self.setWindowTitle(f"GoldShop Manager - {current_user['username']} ({role_display})")
        self.setMinimumSize(QSize(1024, 700))
        self.setWindowState(Qt.WindowMaximized)

        # Widget Principal
        self.main_widget = QWidget()
        self.main_widget.setObjectName("main_widget")
        self.setCentralWidget(self.main_widget)
        self.main_layout = QHBoxLayout(self.main_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        # Construction de la Sidebar
        self._setup_sidebar()

        # Zone de Contenu
        self.content_area = QStackedWidget()
        self.main_layout.addWidget(self.content_area)
        
        self._init_placeholders()
        self.refresh_ui_scaling() 
        self.auto_permissions.install_global(QApplication.instance(), self)

        QTimer.singleShot(120, self._open_first_available_page)
        QTimer.singleShot(3000, self._start_auto_backup)

    def _start_auto_backup(self):
        if getattr(self, 'auto_backup_thread', None):
            return
        from database.auto_backup_worker import AutoBackupWorker
        self.auto_backup_thread = AutoBackupWorker(self.data_manager)
        self.auto_backup_thread.start()

    def closeEvent(self, event):
        """يتم استدعاؤها تلقائياً عند إغلاق نافذة البرنامج"""
        if not self._skip_exit_confirmation and not self._confirm_application_exit():
            event.ignore()
            return

        if hasattr(self, 'auto_backup_thread') and self.auto_backup_thread.isRunning():
            self.auto_backup_thread.stop()
        event.accept()

    def _confirm_application_exit(self):
        dialog = QMessageBox(self)
        apply_dialog_theme(dialog, self, "exitConfirmationDialog")
        dialog.setIcon(QMessageBox.Question)
        dialog.setWindowTitle("Confirmation de sortie")
        dialog.setText("Voulez-vous vraiment quitter le programme ?")
        dialog.setInformativeText("Verifiez que les operations en cours sont terminees avant de fermer.")
        dialog.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        dialog.setDefaultButton(QMessageBox.No)

        yes_button = dialog.button(QMessageBox.Yes)
        no_button = dialog.button(QMessageBox.No)
        if yes_button is not None:
            yes_button.setText("Quitter")
            yes_button.setProperty("danger", True)
        if no_button is not None:
            no_button.setText("Annuler")
            no_button.setProperty("primary", True)

        return dialog.exec() == QMessageBox.Yes

    def open_numpad(self):
        # 🟢 دالة فتح لوحة الأرقام
        if not hasattr(self, 'numpad_dialog') or self.numpad_dialog is None:
            from .tools.virtual_numpad import VirtualNumpad
            self.numpad_dialog = VirtualNumpad("Pavé Numérique", allow_decimal=True, parent=self)
        
        # تصفير الشاشة عند كل فتح
        self.numpad_dialog.clear_display()
        self.numpad_dialog.show()
        self.numpad_dialog.raise_()
        self.numpad_dialog.activateWindow()
        
    def open_keyboard(self):
        if not hasattr(self, 'keyboard_dialog') or self.keyboard_dialog is None:
            from .tools.virtual_keyboard import VirtualKeyboardDialog
            self.keyboard_dialog = VirtualKeyboardDialog(parent=self)
        
        # عند الفتح، نجعل مربع النص فارغاً
        self.keyboard_dialog.display.clear()
        self.keyboard_dialog.show()
        self.keyboard_dialog.raise_()
        self.keyboard_dialog.activateWindow()

    def _parse_permissions(self):
        """تفكيك الصلاحيات بشكل آمن ومتوافق مع نظام إدارة المستخدمين"""
        if hasattr(self.data_manager.users, 'get_user_permissions'):
            return expand_permission_keys(self.data_manager.users.get_user_permissions(self.current_user))
        
        # Fallback إذا لم تكن الدالة موجودة
        perms_str = self.current_user.get('permissions', '[]')
        try:
            if isinstance(perms_str, list):
                return expand_permission_keys(perms_str)
            return expand_permission_keys(json.loads(perms_str))
        except Exception as e:
            logging.error(f"Error parsing permissions: {e}")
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
        raw_permissions = self.current_user.get('permissions', '[]')
        try:
            return json.dumps(raw_permissions, ensure_ascii=False, sort_keys=True)
        except TypeError:
            return str(raw_permissions)

    def _is_admin_user(self):
        return self.current_user.get('role') == 'Admin'

    def _scope_widget(self, widget, permission_key, label=None):
        return set_permission_scope(widget, permission_key, label)

    def _add_scoped_tab(self, tabs, widget, permission_key, label, icon=None):
        self._scope_widget(widget, permission_key, label)
        if icon is None:
            index = tabs.addTab(widget, label)
        else:
            index = tabs.addTab(widget, icon, label)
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
            index = tabs.addTab(placeholder, label)
        else:
            index = tabs.addTab(placeholder, icon, label)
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
        self.auto_permissions.bind(dialog, permission_key, label or permission_key)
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
        }.get(page_id)

    def _open_first_available_page(self):
        """فتح أول صفحة يملك المستخدم صلاحية الوصول إليها بدلاً من الصفر دائماً"""
        for btn in self.nav_group.buttons():
            page_id = self.nav_group.id(btn)
            self.switch_page(page_id)
            btn.setChecked(True)
            return
        
    # ============================================================
    # إعدادات الزووم والستايل
    # ============================================================
    def load_saved_zoom(self):
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    self.zoom_scale = float(config.get("zoom_level", 100)) / 100.0
            except: self.zoom_scale = 1.0

    def get_ui_customization_config(self):
        mtime = self._config_mtime()
        if self._ui_customization_cache is not None and self._ui_customization_cache_mtime == mtime:
            return self._ui_customization_cache

        config = {}
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
            except Exception:
                config = {}
        self._ui_customization_cache = ensure_ui_customization(config)
        self._ui_customization_cache_mtime = mtime
        return self._ui_customization_cache

    def _config_mtime(self):
        try:
            return os.path.getmtime(self.config_file)
        except OSError:
            return None

    def set_ui_customization_config(self, ui_config):
        config = {"ui_customization": copy.deepcopy(ui_config or {})}
        self._ui_customization_cache = ensure_ui_customization(config)
        self._ui_customization_cache_mtime = self._config_mtime()

    def current_ui_theme(self):
        return active_theme(self.get_ui_customization_config())

    def load_scaled_stylesheet(self):
        try:
            style_path = get_resource_path("ui/styles.qss")
            content = ""
            if os.path.exists(style_path):
                with open(style_path, "r", encoding="utf-8") as f:
                    content = f.read()
            def scale_px(m):
                val = int(m.group(1))
                return f"{val}px" if val <= 1 else f"{int(val * self.zoom_scale)}px"
            scaled = re.sub(r'(\d+)px', scale_px, content)
            custom = build_application_stylesheet(self.get_ui_customization_config(), self.zoom_scale)
            stylesheet = f"{scaled}\n{custom}"
            app = QApplication.instance()
            if app is not None and app.styleSheet() != stylesheet:
                app.setStyleSheet(stylesheet)
            if self.styleSheet() != stylesheet:
                self.setStyleSheet(stylesheet)
        except: pass

    def refresh_ui_scaling(self):
        layout = self.current_ui_theme().get("layout", {})
        full_base = int(layout.get("sidebar_full_width", self.base_sidebar_full) or self.base_sidebar_full)
        compact_base = int(layout.get("sidebar_compact_width", self.base_sidebar_compact) or self.base_sidebar_compact)
        self.sidebar_full_width = int(full_base * self.zoom_scale)
        self.sidebar_compact_width = int(compact_base * self.zoom_scale)
        current_width = self.sidebar_full_width if self.is_sidebar_expanded else self.sidebar_compact_width
        if hasattr(self, 'sidebar_container'): self.sidebar_container.setFixedWidth(current_width)
        icon_size = int(20 * self.zoom_scale)
        if hasattr(self, 'nav_group'):
            for btn in self.nav_group.buttons(): btn.setIconSize(QSize(icon_size, icon_size))
        
        if hasattr(self, 'btn_tools_toggle') and self.btn_tools_toggle: self.btn_tools_toggle.setIconSize(QSize(icon_size, icon_size))
        if hasattr(self, 'btn_logout'): self.btn_logout.setIconSize(QSize(icon_size, icon_size))

        self.load_scaled_stylesheet()

    def apply_ui_customization_config(self, ui_config=None):
        if ui_config is not None:
            self.set_ui_customization_config(ui_config)
        if hasattr(self, "sidebar_container"):
            self._rebuild_sidebar_from_layout()
        self.refresh_ui_scaling()
        if hasattr(self, 'auto_permissions'):
            self.setProperty("_auto_permission_dirty", True)
            self.setProperty("_auto_permission_fast_reuse_ready", False)
            self.auto_permissions.scan_if_needed(self)
            for widget in list(getattr(self, 'loaded_pages', {}).values()):
                if widget is not None:
                    widget.setProperty("_auto_permission_dirty", True)
                    widget.setProperty("_auto_permission_fast_reuse_ready", False)
                    self.auto_permissions.scan_if_needed(widget)

    def save_zoom_setting(self):
        current_config = {}
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    current_config = json.load(f)
            except Exception: pass
        
        current_config["zoom_level"] = int(self.zoom_scale * 100)
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(current_config, f, indent=4, ensure_ascii=False)
        except Exception as e:
            logging.error(f"Erreur sauvegarde zoom: {e}")

    def change_zoom(self, amount):
        self.zoom_scale = max(0.6, min(self.zoom_scale + amount, 1.8))
        self.refresh_ui_scaling()
        self.save_zoom_setting()

    def wheelEvent(self, event):
        if event.modifiers() == Qt.ControlModifier:
            self.change_zoom(0.1 if event.angleDelta().y() > 0 else -0.1)
            event.accept()
        else: super().wheelEvent(event)

    def _populate_sidebar_from_layout(self):
        for group in self._sidebar_layout_groups():
            group_label = self._make_sidebar_group_label(group.get("label", ""))
            group_added = False
            for item in group.get("items", []):
                if not self._sidebar_item_allowed(item):
                    continue
                if not group_added and group_label is not None:
                    self.nav_layout.addWidget(group_label)
                    group_added = True
                self._add_sidebar_button(item)

    def _sidebar_layout_groups(self):
        ui_config = self.get_ui_customization_config()
        layout = layout_structure(ui_config)
        catalog = {item["key"]: item for item in DEFAULT_SIDEBAR_ITEMS}
        groups = []
        for group in layout.get("sidebar", {}).get("groups", []):
            items = [
                catalog[key]
                for key in group.get("items", [])
                if key in catalog and not is_layout_hidden(ui_config, key)
            ]
            if items:
                groups.append({"id": group.get("id"), "label": group.get("label", ""), "items": items})
        return groups

    def _make_sidebar_group_label(self, text):
        text = str(text or "").strip()
        if not text:
            return None
        label = QLabel(text.upper())
        label.setObjectName("sidebar_group_label")
        label.setStyleSheet(
            "color: #7b8794; font-size: 11px; font-weight: 800; "
            "padding: 12px 14px 4px 14px;"
        )
        if hasattr(self, "sidebar_group_labels"):
            self.sidebar_group_labels.append(label)
        return label

    def _add_sidebar_button(self, item):
        required_perm = item.get("key")
        if not self._sidebar_item_allowed(item):
            return False

        text = item.get("label", required_perm)
        btn = QPushButton(text)
        btn.setIcon(qta.icon(item.get("icon", "fa5s.circle"), color="#546e7a"))
        btn.setIconSize(QSize(20, 20))
        btn.setCheckable(True)
        btn.setProperty("class", "nav_button")
        btn.setProperty("permission_key", required_perm)
        btn.setProperty("permission_label", text)
        btn.setProperty("ui_element_type", "navigation")
        btn.setCursor(Qt.PointingHandCursor)

        self.button_texts[btn] = text
        self.nav_group.addButton(btn, int(item.get("page_id", -1)))
        self.nav_layout.addWidget(btn)
        return True

    def _sidebar_item_allowed(self, item):
        required_perm = item.get("key")
        return bool(required_perm and self.has_permission(required_perm))

    def _rebuild_sidebar_from_layout(self):
        if not hasattr(self, "sidebar_container"):
            return
        old_sidebar = self.sidebar_container
        current_page = self.content_area.currentIndex() if hasattr(self, "content_area") else None
        try:
            self.main_layout.removeWidget(old_sidebar)
        except RuntimeError:
            return
        old_sidebar.setParent(None)
        old_sidebar.deleteLater()
        self.button_texts = {}
        self._setup_sidebar(insert_index=0)
        if current_page is not None:
            button = self.nav_group.button(current_page)
            if button is not None:
                button.setChecked(True)

    def _setup_sidebar(self, insert_index=None):
        self.sidebar_container = QFrame()
        self.sidebar_container.setObjectName("sidebar_container")
        self.sidebar_container.setFixedWidth(self.sidebar_full_width)
        
        sidebar_main_layout = QVBoxLayout(self.sidebar_container)
        sidebar_main_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_main_layout.setSpacing(0)

        # 1. Header
        self.header_container = QWidget()
        self.header_container.setObjectName("header_container")
        self.header_container.setFixedHeight(80)
        
        header_layout = QHBoxLayout(self.header_container)
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon('fa5s.gem', color='#0f8f83').pixmap(32, 32))
        self.lbl_title = QLabel("GoldShop")
        self.lbl_title.setStyleSheet("font-size: 20px; font-weight: 800; color: #2c3e50; font-family: 'Segoe UI';")
        
        header_layout.addWidget(lbl_icon)
        header_layout.addWidget(self.lbl_title)
        header_layout.addStretch()
        
        sidebar_main_layout.addWidget(self.header_container)

        # 2. Scroll Area
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setObjectName("sidebar_scroll")
        
        # 🟢 تفعيل التمرير باللمس (السحب بالإصبع) للشريط الجانبي
        QScroller.grabGesture(self.scroll_area.viewport(), QScroller.LeftMouseButtonGesture)
        
        self.nav_content = QWidget()
        self.nav_content.setObjectName("nav_content")
        self.nav_layout = QVBoxLayout(self.nav_content)
        self.nav_layout.setContentsMargins(0, 10, 0, 10)
        self.nav_layout.setSpacing(5)

        self.nav_group = QButtonGroup(self)
        self.nav_group.idClicked.connect(self.switch_page)
        self.sidebar_group_labels = []

        self._populate_sidebar_from_layout()

        self.nav_layout.addStretch()
        self.scroll_area.setWidget(self.nav_content)
        sidebar_main_layout.addWidget(self.scroll_area)

        # 3. Footer (القسم السفلي الثابت)
        self.footer_container = QWidget()
        footer_layout = QVBoxLayout(self.footer_container)
        footer_layout.setContentsMargins(0, 5, 0, 5)
        footer_layout.setSpacing(5)

        # 🟢 إضافة زر الأدوات ليكون ثابتاً في الأسفل فوق تسجيل الخروج
        tool_perms = ['tool_calculator', 'tool_audit', 'tool_zakat', 'tool_market_prices']
        if any(self.has_permission(p) for p in tool_perms):
            self.btn_tools_toggle = QPushButton("Outils")
            self.btn_tools_toggle.setIcon(qta.icon("fa5s.toolbox", color="#0f8f83"))
            self.btn_tools_toggle.setIconSize(QSize(20, 20))
            self.btn_tools_toggle.setProperty("class", "nav_button")
            self.btn_tools_toggle.setProperty("permission_key", "footer_tools")
            self.btn_tools_toggle.setProperty("permission_label", "Outils")
            self.btn_tools_toggle.setProperty("ui_element_type", "navigation")
            self.btn_tools_toggle.setCursor(Qt.PointingHandCursor)
            self.btn_tools_toggle.clicked.connect(self.open_tools_dialog)
            
            self.button_texts[self.btn_tools_toggle] = "Outils"
            footer_layout.addWidget(self.btn_tools_toggle)

        # زر تسجيل الخروج
        self.btn_logout = QPushButton("Déconnexion")
        self.btn_logout.setIcon(qta.icon("fa5s.sign-out-alt", color="#c0392b"))
        self.btn_logout.setIconSize(QSize(20, 20))
        self.btn_logout.setProperty("class", "nav_button")
        self.btn_logout.setCursor(Qt.PointingHandCursor)
        self.btn_logout.clicked.connect(self.logout_app)
        self.button_texts[self.btn_logout] = "Déconnexion"
        footer_layout.addWidget(self.btn_logout)

        line2 = QFrame()
        line2.setFrameShape(QFrame.HLine)
        line2.setStyleSheet("background-color: #bdc3c7; margin: 5px;")
        footer_layout.addWidget(line2)
        
        self.btn_toggle = QPushButton("Réduire")
        self.btn_toggle.setIcon(qta.icon("fa5s.chevron-left", color="#b0bec5"))
        self.btn_toggle.setFlat(True)
        self.btn_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_toggle.clicked.connect(self.toggle_sidebar)
        footer_layout.addWidget(self.btn_toggle)

        sidebar_main_layout.addWidget(self.footer_container)
        if insert_index is None:
            self.main_layout.addWidget(self.sidebar_container)
        else:
            self.main_layout.insertWidget(insert_index, self.sidebar_container)
        if not self.is_sidebar_expanded:
            self.lbl_title.hide()
            for label in getattr(self, "sidebar_group_labels", []):
                label.hide()
            for btn in self.nav_group.buttons():
                btn.setText("")
                if btn in self.button_texts:
                    btn.setToolTip(self.button_texts[btn])
            if hasattr(self, 'btn_tools_toggle') and self.btn_tools_toggle:
                self.btn_tools_toggle.setText("")
                self.btn_tools_toggle.setToolTip("Outils")
            self.btn_logout.setText("")
    # ============================================================
    # وظائف الواجهة والأدوات
    # ============================================================

    def open_tools_dialog(self):
        dlg = ToolsDialog(self, self)
        self._bind_scoped_dialog(dlg, "footer_tools", "Outils")
        dlg.exec()

    def open_global_audit(self):
        if not hasattr(self, 'audit_dialog') or self.audit_dialog is None:
            from .tools.audit_tool import GlobalAuditDialog
            self.audit_dialog = GlobalAuditDialog(self.data_manager, self.current_user, self)
        self._bind_scoped_dialog(self.audit_dialog, "tool_audit", "Controle caisse")
        self.audit_dialog.show()
        self.audit_dialog.raise_()
        self.audit_dialog.activateWindow()

    def open_market_tool(self):
        self.switch_page(10)
        if self.nav_group.checkedButton():
            self.nav_group.setExclusive(False)
            self.nav_group.checkedButton().setChecked(False)
            self.nav_group.setExclusive(True)

    def logout_app(self):
        confirm = QMessageBox.question(self, "Déconnexion", 
                                       "Voulez-vous vraiment vous déconnecter ?", 
                                       QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            self._skip_exit_confirmation = True
            try:
                if self.close():
                    os.execl(sys.executable, sys.executable, *sys.argv)
            finally:
                self._skip_exit_confirmation = False

    def open_zakat(self):
        if not hasattr(self, 'zakat_dialog') or self.zakat_dialog is None:
            from .tools.zakat_calculator import ZakatCalculatorDialog
            self.zakat_dialog = ZakatCalculatorDialog(self.data_manager, self)
        self._bind_scoped_dialog(self.zakat_dialog, "tool_zakat", "Calculateur zakat")
        self.zakat_dialog.show()
        self.zakat_dialog.raise_()
        self.zakat_dialog.activateWindow()

    def open_calculator(self):
        # 🟢 تم إرجاعها تقبل self فقط بناءً على نسختك الأصلية لتفادي الخطأ
        if not hasattr(self, 'calc_dialog') or self.calc_dialog is None:
            from .tools.gold_calculator import GoldCalculatorDialog
            self.calc_dialog = GoldCalculatorDialog(self)
        self._bind_scoped_dialog(self.calc_dialog, "tool_calculator", "Calculatrice or")
        self.calc_dialog.show()
        self.calc_dialog.raise_()
        self.calc_dialog.activateWindow()

    def toggle_sidebar(self):
        if self.is_sidebar_expanded:
            target_width = self.sidebar_compact_width 
        else:
            target_width = self.sidebar_full_width

        self.anim = QPropertyAnimation(self.sidebar_container, b"minimumWidth")
        self.anim.setDuration(250)
        self.anim.setEndValue(target_width)
        self.anim.setEasingCurve(QEasingCurve.InOutQuad)
        self.anim.start()

        self.anim_max = QPropertyAnimation(self.sidebar_container, b"maximumWidth")
        self.anim_max.setDuration(250)
        self.anim_max.setEndValue(target_width)
        self.anim_max.start()

        if self.is_sidebar_expanded:
            self.lbl_title.hide()
            for label in getattr(self, "sidebar_group_labels", []):
                label.hide()
            self.btn_toggle.setIcon(qta.icon("fa5s.chevron-right", color="#b0bec5"))
            self.btn_toggle.setText("")
            for btn in self.nav_group.buttons():
                btn.setText("")
                if btn in self.button_texts: btn.setToolTip(self.button_texts[btn])
            
            if hasattr(self, 'btn_tools_toggle') and self.btn_tools_toggle:
                self.btn_tools_toggle.setText("")
                self.btn_tools_toggle.setToolTip("Outils")
                
            self.btn_logout.setText("")
            if self.btn_logout in self.button_texts: self.btn_logout.setToolTip(self.button_texts[self.btn_logout])

        else:
            self.lbl_title.show()
            for label in getattr(self, "sidebar_group_labels", []):
                label.show()
            self.btn_toggle.setIcon(qta.icon("fa5s.chevron-left", color="#b0bec5"))
            self.btn_toggle.setText("Réduire")
            for btn in self.nav_group.buttons():
                if btn in self.button_texts: btn.setText(self.button_texts[btn])
                btn.setToolTip("")
                
            if hasattr(self, 'btn_tools_toggle') and self.btn_tools_toggle:
                self.btn_tools_toggle.setText(self.button_texts.get(self.btn_tools_toggle, "Outils & Calculs"))
                self.btn_tools_toggle.setToolTip("")

            if self.btn_logout in self.button_texts: self.btn_logout.setText(self.button_texts[self.btn_logout])
            self.btn_logout.setToolTip("")

        self.is_sidebar_expanded = not self.is_sidebar_expanded

    def _init_placeholders(self):
        for i in range(13): 
            label = QLabel(f"Chargement de la page {i}...")
            label.setAlignment(Qt.AlignCenter)
            self.content_area.addWidget(label)

    def _prime_auto_permission_discovery(self):
        """Warm-load admin pages so runtime button permissions become available."""
        if not self._is_admin_user():
            return
        if getattr(self, "_auto_permission_priming", False):
            return

        self._auto_permission_priming = True
        self._auto_permission_prime_queue = list(range(self.content_area.count()))
        self._prime_next_auto_permission_page()

    def _prime_next_auto_permission_page(self):
        if not getattr(self, "_auto_permission_prime_queue", None):
            self._auto_permission_priming = False
            self.auto_permissions.scan(self)
            return

        page_id = self._auto_permission_prime_queue.pop(0)
        try:
            widget = self._load_page(page_id)
            if widget is not None:
                self.auto_permissions.scan(widget)
        except Exception as exc:
            logging.warning("Auto permission discovery skipped page %s: %s", page_id, exc)

        QTimer.singleShot(120, self._prime_next_auto_permission_page)

    # ============================================================
    # تحميل الصفحات والتبويبات المسموحة فقط
    # ============================================================
    def _load_page(self, page_id):
        if page_id in self.loaded_pages:
            return self.loaded_pages[page_id]

        widget = None
        
        # 0. Dashboard
        if page_id == 0: 
            from .widgets.dashboard.dashboard_view import DashboardView
            widget = self._scope_widget(DashboardView(self.data_manager), "nav_dashboard", "Tableau de Bord")

        # 1. Inventory
        elif page_id == 1:
            from .widgets.inventory.inventory_list import InventoryListTab
            from .widgets.inventory.tabs_batches.tabs_batches import InventoryFormTab
            
            tabs = QTabWidget()
            tabs.setStyleSheet("QTabBar::tab { height: 40px; width: 180px; font-weight: bold; font-size: 13px; }")
            
            inventory_tabs = {}
            
            if self.has_permission('tab_inv_list'):
                def make_inventory_list():
                    tab = InventoryListTab(self.data_manager)
                    inventory_tabs["list"] = tab
                    form = inventory_tabs.get("form")
                    if form is not None:
                        form.item_saved.connect(tab.reset_and_load)
                    return tab

                self._add_lazy_scoped_tab(tabs, make_inventory_list, 'tab_inv_list', "Stock", qta.icon("fa5s.box-open"))
                
            if self.has_permission('tab_inv_form'):
                def make_inventory_form():
                    tab = InventoryFormTab(self.data_manager)
                    inventory_tabs["form"] = tab
                    list_tab = inventory_tabs.get("list")
                    if list_tab is not None:
                        tab.item_saved.connect(list_tab.reset_and_load)
                    return tab

                self._add_lazy_scoped_tab(tabs, make_inventory_form, 'tab_inv_form', "Ajouter Produit", qta.icon("fa5s.plus-circle"))

            widget = tabs if tabs.count() > 0 else None
            
        # 2. Sales
        elif page_id == 2: 
            from .widgets.sales.sales_view import SalesView
            widget = self._scope_widget(SalesView(self.data_manager, self.current_user), "nav_sales", "Point de Vente")

        # 3. Partners
        elif page_id == 3:
            from .widgets.partners.clients_tab import ClientsTab
            from .widgets.partners.suppliers_view import SuppliersView
            tabs = QTabWidget()
            if self.has_permission('tab_clients'):
                self._add_lazy_scoped_tab(tabs, lambda: ClientsTab(self.data_manager), 'tab_clients', "Clients")
            if self.has_permission('tab_suppliers'):
                self._add_lazy_scoped_tab(tabs, lambda: SuppliersView(self.data_manager), 'tab_suppliers', "Fournisseurs")
            widget = tabs if tabs.count() > 0 else None

        # 4. Services
        elif page_id == 4:
            from .widgets.services.repairs_view import RepairsView
            from .widgets.services.artisans_tab import ArtisansTab 
            tabs = QTabWidget()
            if self.has_permission('tab_repairs'):
                self._add_lazy_scoped_tab(tabs, lambda: RepairsView(self.data_manager), 'tab_repairs', "Reparations")
            if self.has_permission('tab_artisans'):
                self._add_lazy_scoped_tab(tabs, lambda: ArtisansTab(self.data_manager), 'tab_artisans', "Artisans")
            widget = tabs if tabs.count() > 0 else None

        # 5. Finance
        elif page_id == 5:
            from .widgets.finance.cashbox_view import CashBoxView
            from .widgets.finance.expenses_view import ExpensesView
            from .widgets.finance.treasury_dashboard import TreasuryDashboard
            from .widgets.finance.treasury_operations_tab import TreasuryOperationsTab
            
            tabs = QTabWidget()
            if self.has_permission('finance_view'):
                self._add_lazy_scoped_tab(tabs, lambda: TreasuryDashboard(self.data_manager), 'finance_view', "Vue d'ensemble")
            
            if self.has_permission('tab_treasury_ops'):
                self._add_lazy_scoped_tab(tabs, lambda: TreasuryOperationsTab(self.data_manager), 'tab_treasury_ops', "Operations Rapides")
                
            if self.has_permission('tab_cashbox'):
                self._add_lazy_scoped_tab(tabs, lambda: CashBoxView(self.data_manager), 'tab_cashbox', "Journal de Caisse")
                
            if self.has_permission('tab_expenses'):
                self._add_lazy_scoped_tab(tabs, lambda: ExpensesView(self.data_manager), 'tab_expenses', "Depenses")
                

            widget = tabs if tabs.count() > 0 else None

        # 6. Master Data
        elif page_id == 6:
            from .widgets.master_data.metals_tab import MetalsTab
            from .widgets.master_data.categories_tab import CategoriesTab
            from .widgets.master_data.locations_tab import LocationsTab
            from .widgets.master_data.currencies_tab import CurrenciesTab
            from .widgets.master_data.treasury_locations_tab import TreasuryLocationsTab
            from .widgets.master_data.expense_categories_tab import ExpenseCategoriesTab
            from .widgets.master_data.product_names_tab import ProductNamesTab
            from .widgets.master_data.invoice_notes_tab import InvoiceNotesTab
            
            tabs = QTabWidget()
            
            if self.has_permission('tab_metals'):
                self._add_lazy_scoped_tab(tabs, lambda: MetalsTab(self.data_manager), 'tab_metals', "Types de Metaux")
                
            if self.has_permission('tab_categories'):
                self._add_lazy_scoped_tab(tabs, lambda: CategoriesTab(self.data_manager), 'tab_categories', "Categories (Produits)")
                
            if self.has_permission('tab_product_names'):
                self._add_lazy_scoped_tab(tabs, lambda: ProductNamesTab(self.data_manager), 'tab_product_names', "Designations (Noms)")
                
            if self.has_permission('tab_locations'):
                self._add_lazy_scoped_tab(tabs, lambda: LocationsTab(self.data_manager), 'tab_locations', "Emplacements (Stock)")
                
            if self.has_permission('tab_currencies'):
                self._add_lazy_scoped_tab(tabs, lambda: CurrenciesTab(self.data_manager), 'tab_currencies', "Devises (Change)")
                
            if self.has_permission('tab_treasury_locs'):
                self._add_lazy_scoped_tab(tabs, lambda: TreasuryLocationsTab(self.data_manager), 'tab_treasury_locs', "Coffres & Caisses")
                
            if self.has_permission('tab_exp_cats'):
                self._add_lazy_scoped_tab(tabs, lambda: ExpenseCategoriesTab(self.data_manager), 'tab_exp_cats', "Categories Depenses")
                
            if self.has_permission('tab_invoice_notes'):  # ou utilisez une autre permission existante si vous préférez
                self._add_lazy_scoped_tab(tabs, lambda: InvoiceNotesTab(self.data_manager), 'tab_invoice_notes', "Notes Facture")
                
            widget = tabs if tabs.count() > 0 else None

        # 7. Settings & Users
        elif page_id == 7:
            from .widgets.settings.settings_tab import SettingsTab
            from .widgets.settings.users_view import UsersManagementView
            tabs = QTabWidget()
            # قمنا بزيادة العرض قليلاً (160px بدلاً من 150px) ليتسع لاسم التبويبة الجديدة
            tabs.setStyleSheet("QTabBar::tab { height: 40px; width: 160px; font-weight: bold; }")
            
            if self.has_permission('tab_config'):
                self._add_lazy_scoped_tab(tabs, lambda: SettingsTab(self.data_manager), 'tab_config', "Configuration", qta.icon("fa5s.cogs"))
            
            if self.has_permission('tab_users'):
                self._add_lazy_scoped_tab(tabs, lambda: UsersManagementView(self.data_manager), 'tab_users', "Utilisateurs", qta.icon("fa5s.users-cog"))

            # 🟢 إضافة تبويبة السجلات (System Logs) في نفس المستوى
            # نتحقق من صلاحية جديدة (tab_system_logs) أو نستخدم صلاحية الإعدادات كبديل
            if self.has_permission('tab_system_logs') or self.has_permission('tab_config'):
                from .widgets.settings.system_logs_tab import SystemLogsTab
                self._add_lazy_scoped_tab(tabs, lambda: SystemLogsTab(self.data_manager), 'tab_system_logs', "Logs Systeme", qta.icon("fa5s.clipboard-list"))
            
            widget = tabs if tabs.count() > 0 else None

        # 8. Reports
        elif page_id == 8: 
            from .widgets.reports.reports_view import ReportsView
            widget = self._scope_widget(ReportsView(self.data_manager), "nav_reports", "Rapports")
        
        # 9. History
        elif page_id == 9: 
            from .widgets.history.achievements_tab import AchievementsTab
            from .widgets.history.sales_history import SalesHistoryTab
            from .widgets.history.session_history import SessionHistoryTab
            tabs = QTabWidget()
            if self.has_permission('tab_hist_sessions'):
                self._add_lazy_scoped_tab(tabs, lambda: SessionHistoryTab(self.data_manager), 'tab_hist_sessions', "Sessions & Caisse", qta.icon("fa5s.cash-register"))
            if self.has_permission('tab_hist_sales'):
                self._add_lazy_scoped_tab(tabs, lambda: SalesHistoryTab(self.data_manager), 'tab_hist_sales', "Historique Ventes", qta.icon("fa5s.shopping-cart"))
            if self.has_permission('tab_hist_products'):
                self._add_lazy_scoped_tab(tabs, lambda: AchievementsTab(self.data_manager), 'tab_hist_products', "Tableau des Realisations", qta.icon("fa5s.barcode"))
            widget = tabs if tabs.count() > 0 else None
            
        # 10. Market
        elif page_id == 10: 
            from .tools.market_view import MarketView
            widget = self._scope_widget(MarketView(self.data_manager), "nav_market", "Marche")

        elif page_id == 11:
            from .widgets.payment.clients import ClientExcelTab
            can_correct_sales = (
                self.current_user.get('role') == 'Admin'
                or self.has_permission('act_sale_correction')
            )
            widget = self._scope_widget(ClientExcelTab(
                self.data_manager,
                current_user=self.current_user,
                can_correct_sales=can_correct_sales
            ), "nav_versement", "Versements & Dettes")

        if widget:
            page_scope = self._page_permission_key(page_id)
            if isinstance(widget, QTabWidget):
                self._apply_tab_layout(widget, page_scope)
            if page_scope:
                self.auto_permissions.bind(widget, page_scope, self._page_permission_label(page_id))
            old_widget = self.content_area.widget(page_id)
            self.content_area.removeWidget(old_widget)
            self.content_area.insertWidget(page_id, widget)
            self.loaded_pages[page_id] = widget
            return widget
        
        return None
    
    def switch_page(self, page_id):
        allowed_pages = {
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
            11: "nav_versement" 
        }
        
        required_perm = allowed_pages.get(page_id)
        if required_perm and not self.has_permission(required_perm):
            QMessageBox.warning(self, "Accès refusé", "Vos autorisations ne vous permettent pas d'accéder à cette page.")
            return

        if page_id not in self.loaded_pages:
            self._pending_page_id = page_id
            self.content_area.setCurrentIndex(page_id)
            QTimer.singleShot(PAGE_BUILD_DELAY_MS, lambda pid=page_id: self._finish_switch_page(pid))
            return

        self._finish_switch_page(page_id)

    def _finish_switch_page(self, page_id):
        pending_page = getattr(self, "_pending_page_id", page_id)
        if page_id not in self.loaded_pages and pending_page != page_id:
            return

        try:
            widget = self._load_page(page_id)
            if widget:
                self._pending_page_id = None
                self.content_area.setCurrentIndex(page_id)
                self.trigger_refresh(widget)

            else:
                self._pending_page_id = None
                QMessageBox.warning(self, "Accès refusé", "Vous n'êtes pas autorisé à consulter les onglets internes de cette section.")

        except Exception as e:
            self._pending_page_id = None
            QMessageBox.critical(self, "Erreur", f"Erreur lors du chargement de la page {page_id}:\n{e}")
            logging.error(f"Page Load Error: {e}", exc_info=True)

    def trigger_refresh(self, widget):
        if not widget: return

        if isinstance(widget, QTabWidget):
            self._ensure_lazy_tab_loaded(widget)
            current_tab = widget.currentWidget()
            self.trigger_refresh(current_tab) 
            
            if not getattr(widget, '_refresh_connected', False):
                widget.currentChanged.connect(
                    lambda index, tabs=widget: self.trigger_refresh(self._ensure_lazy_tab_loaded(tabs, index))
                )
                widget._refresh_connected = True
            return

        method_name, _method = self._refresh_method_for(widget)
        if method_name:
            self._schedule_refresh(widget, method_name)

    def _refresh_method_for(self, widget):
        refresh_methods = [
            'refresh_data',
            'refresh_all_data',
            'load_data',
            'reset_and_load',
            'load_inventory_data',
            'refresh_dashboard',
            'generate_report',
        ]
        for method_name in refresh_methods:
            if hasattr(widget, method_name):
                method = getattr(widget, method_name)
                if callable(method):
                    return method_name, method
        return None, None

    def _schedule_refresh(self, widget, method_name):
        if not is_live_widget(widget) or has_deferred_initial_load(widget):
            return
        if widget.property(SCHEDULED_REFRESH_PROP):
            return

        widget.setProperty(SCHEDULED_REFRESH_PROP, True)
        QTimer.singleShot(
            PAGE_REFRESH_DELAY_MS,
            lambda w=widget, name=method_name: self._run_scheduled_refresh(w, name),
        )

    def _run_scheduled_refresh(self, widget, method_name):
        if not is_live_widget(widget):
            return

        widget.setProperty(SCHEDULED_REFRESH_PROP, False)
        if has_deferred_initial_load(widget):
            return

        method = getattr(widget, method_name, None)
        if not callable(method):
            return

        try:
            if method_name == 'reset_and_load' and hasattr(widget, 'load_combos'):
                widget.load_combos()
            method()
        except RuntimeError:
            return
        except Exception as exc:
            logging.error("Deferred page refresh failed for %s: %s", method_name, exc, exc_info=True)
        finally:
            if hasattr(self, 'auto_permissions') and is_live_widget(widget):
                QTimer.singleShot(0, lambda w=widget: self.auto_permissions.scan_if_needed(w))
