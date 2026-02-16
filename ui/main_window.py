# ui/main_window.py

import os
import sys
import re
import json
import logging
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                               QStackedWidget, QLabel, QPushButton, QFrame, QButtonGroup, 
                               QTabWidget, QMessageBox, QScrollArea)
from PySide6.QtCore import Qt, QSize, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QPixmap, QIcon
import qtawesome as qta


# ============================================================
# استيراد واجهات التبويبات (Widgets)
# ============================================================

# 0. Dashboard
from .widgets.dashboard.dashboard_view import DashboardView
# 1. Inventory
from .widgets.inventory.inventory_view import InventoryView
# 2. Sales (POS)
from .widgets.sales.sales_view import SalesView
# 3. Partners
from .widgets.partners.suppliers_view import SuppliersView
from .widgets.partners.clients_tab import ClientsTab
# 4. Services
from .widgets.services.repairs_view import RepairsView
# 5. Finance
from .widgets.finance.cashbox_view import CashBoxView
from .widgets.finance.expenses_view import ExpensesView
# 6. Master Data
from .widgets.master_data.metals_tab import MetalsTab
from .widgets.master_data.categories_tab import CategoriesTab
from .widgets.master_data.locations_tab import LocationsTab
# 7. Settings
from .widgets.settings.settings_tab import SettingsTab
# 8. Reports
from .widgets.reports.reports_view import ReportsView

# 9. History (Importation dynamique ou directe)
# سنقوم باستيرادها داخل _load_page لتجنب الأخطاء إذا لم يكن الملف جاهزاً

from .tools.gold_calculator import GoldCalculatorDialog
from .tools.zakat_calculator import ZakatCalculatorDialog
from .tools.market_view import MarketView
from .tools.audit_tool import GlobalAuditDialog


def get_resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

class MainWindow(QMainWindow):
    def __init__(self, data_manager, current_user): 
        super().__init__()
        self.data_manager = data_manager
        self.current_user = current_user 

        self.config_file = "config.json"
        
        # --- إعدادات الزووم ---
        self.zoom_scale = 1.0  # 1.0 تعني 100% (الوضع الطبيعي)

        self.load_saved_zoom()

        self.base_sidebar_full = 250
        self.base_sidebar_compact = 70
        # ---------------------

        self.loaded_pages = {} 
        self.is_sidebar_expanded = True
        
        # نستخدم القيم المعدلة بناءً على الزووم
        self.sidebar_full_width = int(self.base_sidebar_full * self.zoom_scale)
        self.sidebar_compact_width = int(self.base_sidebar_compact * self.zoom_scale)
        self.button_texts = {} 

        self.setWindowTitle(f"GoldShop Manager - {current_user['full_name']} ({current_user['role']})")
        self.setMinimumSize(QSize(1024, 700)) # تقليل الحد الأدنى قليلاً للشاشات الصغيرة
        self.setWindowState(Qt.WindowMaximized)

        # ... (تحميل الأيقونة - لا تغيير) ...

        # Widget Principal
        self.main_widget = QWidget()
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
        
        # تحميل الستايل مع تطبيق الزووم الافتراضي
        self.refresh_ui_scaling() 

        # الصفحة الافتراضية
        self.switch_page(0) 
        if self.nav_group.button(0): 
            self.nav_group.button(0).setChecked(True)

    def load_saved_zoom(self):
        """قراءة ملف التكوين وتطبيق نسبة الزووم عند البدء"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    
                    # قراءة القيمة (عادة تكون محفوظة كنسبة مئوية 100, 120...)
                    saved_zoom_level = config.get("zoom_level", 100)
                    
                    # تحويلها إلى رقم عشري (1.0, 1.2...)
                    self.zoom_scale = float(saved_zoom_level) / 100.0
                    
            except Exception as e:
                logging.error(f"Erreur chargement zoom: {e}")
                self.zoom_scale = 1.0 # العودة للافتراضي في حال الخطأ

    def load_stylesheet(self):
        try:
            style_path = get_resource_path("ui/styles.qss")
            if os.path.exists(style_path):
                with open(style_path, "r", encoding="utf-8") as f:
                    style_content = f.read()
                
                # إذا كان هناك تكبير أو تصغير، نعدل حجم الخطوط
                if self.current_zoom_step != 0:
                    # دالة مساعدة لتغيير الرقم الموجود داخل النص
                    def adjust_size(match):
                        original_size = int(match.group(1))
                        new_size = original_size + self.current_zoom_step
                        # وضع حد أدنى وأقصى لعدم تشوه الواجهة (مثلاً بين 8px و 30px)
                        new_size = max(8, min(new_size, 30))
                        return f"font-size: {new_size}px"

                    # البحث عن نمط "font-size: 13px" واستبدال الرقم
                    style_content = re.sub(r'font-size:\s*(\d+)px', adjust_size, style_content)

                self.setStyleSheet(style_content)
            else:
                logging.warning(f"Fichier de style introuvable: {style_path}")
        except Exception as e:
            logging.error(f"Erreur chargement style: {e}")


    def load_scaled_stylesheet(self):
        """قراءة ملف QSS وضرب كل قيمة بكسل في معامل الزووم"""
        try:
            style_path = get_resource_path("ui/styles.qss")
            if os.path.exists(style_path):
                with open(style_path, "r", encoding="utf-8") as f:
                    content = f.read()

                # دالة لاستبدال الأرقام
                def scale_pixel_value(match):
                    original_val = int(match.group(1))
                    # الحفاظ على 1px كما هي للحدود حتى لا تختفي
                    if original_val <= 1: 
                        return f"{original_val}px"
                    
                    new_val = int(original_val * self.zoom_scale)
                    return f"{new_val}px"

                # البحث عن أي رقم متبوع بـ px (مثلاً 13px, 250px, 10px)
                # Regex: (\d+)px
                scaled_content = re.sub(r'(\d+)px', scale_pixel_value, content)
                
                self.setStyleSheet(scaled_content)
            else:
                logging.warning(f"Fichier de style introuvable: {style_path}")
        except Exception as e:
            logging.error(f"Erreur chargement style: {e}")

    def refresh_ui_scaling(self):
        """وظيفة مركزية لتحديث كل شيء (CSS + Python Sizes)"""
        
        # 1. تحديث متغيرات Python (عرض القائمة الجانبية)
        self.sidebar_full_width = int(self.base_sidebar_full * self.zoom_scale)
        self.sidebar_compact_width = int(self.base_sidebar_compact * self.zoom_scale)
        
        # تطبيق العرض الجديد على القائمة فوراً
        current_width = self.sidebar_full_width if self.is_sidebar_expanded else self.sidebar_compact_width
        if hasattr(self, 'sidebar_container'):
            self.sidebar_container.setFixedWidth(current_width)

        # 2. تحديث أحجام الأيقونات في القائمة الجانبية
        icon_size = int(20 * self.zoom_scale) # الحجم الأصلي 20
        if hasattr(self, 'nav_group'):
            for btn in self.nav_group.buttons():
                btn.setIconSize(QSize(icon_size, icon_size))
        
        # تحديث أيقونات الأزرار الأخرى في القائمة
        if hasattr(self, 'btn_calc'): self.btn_calc.setIconSize(QSize(icon_size, icon_size))
        if hasattr(self, 'btn_zakat') and self.btn_zakat: self.btn_zakat.setIconSize(QSize(icon_size, icon_size))
        if hasattr(self, 'btn_logout'): self.btn_logout.setIconSize(QSize(icon_size, icon_size))

        # 3. تحديث ملف الستايل (CSS)
        self.load_scaled_stylesheet()


    def save_zoom_setting(self):
        """حفظ نسبة الزووم الحالية في ملف config.json"""
        current_config = {}
        
        # 1. قراءة الإعدادات الحالية حتى لا نمسح البيانات الأخرى (مثل اسم الطابعة)
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    current_config = json.load(f)
            except Exception:
                pass # إذا كان الملف تالفاً سنكتب إعدادات جديدة
        
        # 2. تحديث قيمة الزووم فقط
        # نحفظها كعدد صحيح (مثلاً 1.2 تصبح 120) لتتوافق مع SettingsTab
        current_config["zoom_level"] = int(self.zoom_scale * 100)
        
        # 3. كتابة الملف
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(current_config, f, indent=4, ensure_ascii=False)
        except Exception as e:
            logging.error(f"Erreur sauvegarde zoom: {e}")

    def change_zoom(self, amount):
        """تطبيق التغيير وإعادة رسم الواجهة وحفظ الإعدادات"""
        new_scale = self.zoom_scale + amount
        # حدود الزووم (0.6 إلى 1.8)
        self.zoom_scale = max(0.6, min(new_scale, 1.8))
        
        self.refresh_ui_scaling()
        
        # حفظ الحالة الجديدة تلقائياً
        self.save_zoom_setting()  # <--- الدالة الجديدة


    def wheelEvent(self, event):
        """التقاط حدث العجلة مع زر CTRL"""
        if event.modifiers() == Qt.ControlModifier:
            delta = event.angleDelta().y()
            if delta > 0:
                self.change_zoom(0.1) # تكبير بـ 10%
            else:
                self.change_zoom(-0.1) # تصغير بـ 10%
            event.accept()
        else:
            super().wheelEvent(event)
    def _setup_sidebar(self):
        self.sidebar_container = QFrame()
        self.sidebar_container.setObjectName("sidebar_container")
        self.sidebar_container.setFixedWidth(self.sidebar_full_width)
        
        # التخطيط الرئيسي للقائمة (بدون هوامش)
        sidebar_main_layout = QVBoxLayout(self.sidebar_container)
        sidebar_main_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_main_layout.setSpacing(0)

        # ============================================
        # 1. الجزء العلوي الثابت (Header)
        # ============================================
        self.header_container = QWidget()
        self.header_container.setObjectName("header_container")
        self.header_container.setFixedHeight(80)
        
        header_layout = QHBoxLayout(self.header_container)
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon('fa5s.gem', color='#d4af37').pixmap(32, 32))
        self.lbl_title = QLabel("GoldShop")
        self.lbl_title.setStyleSheet("font-size: 20px; font-weight: 800; color: #2c3e50; font-family: 'Segoe UI';")
        
        header_layout.addWidget(lbl_icon)
        header_layout.addWidget(self.lbl_title)
        header_layout.addStretch()
        
        sidebar_main_layout.addWidget(self.header_container)

        # ============================================
        # 2. الجزء الأوسط القابل للتمرير (Scroll Area)
        # ============================================
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame) # إخفاء حدود السكرول
        self.scroll_area.setObjectName("sidebar_scroll") # للتنسيق في CSS
        
        # الحاوية الداخلية للأزرار
        self.nav_content = QWidget()
        self.nav_content.setObjectName("nav_content") # هام للستايل
        self.nav_layout = QVBoxLayout(self.nav_content)
        self.nav_layout.setContentsMargins(0, 10, 0, 10)
        self.nav_layout.setSpacing(5)

        # --- إضافة الأزرار ---
        self.nav_group = QButtonGroup(self)
        self.nav_group.idClicked.connect(self.switch_page)

        buttons_info = [
            (0, "Tableau de Bord", "fa5s.chart-line"),
            (1, "Stock & Produits", "fa5s.ring"), 
            (2, "Point de Vente (POS)", "fa5s.cash-register"),
            (3, "Partenaires", "fa5s.users"),
            (4, "Atelier & Services", "fa5s.tools"),
            (5, "Finance & Caisse", "fa5s.wallet"),
            (8, "Rapports (HLM)", "fa5s.chart-pie"),
            (9, "Historique & Traçabilité", "fa5s.history"),
            (6, "Données de Base", "fa5s.database"), 
            (7, "Paramètres", "fa5s.cog")
        ]

        for btn_id, text, icon_name in buttons_info:
            if self.current_user:
                role = self.current_user['role']
                if btn_id == 7 and role != 'Admin': continue
                if btn_id == 8 and role not in ['Admin', 'Manager']: continue
                if btn_id == 5 and role == 'Artisan': continue
                if btn_id == 9 and role not in ['Admin', 'Manager']: continue 

            btn = QPushButton(text)
            btn.setIcon(qta.icon(icon_name, color="#546e7a"))
            btn.setIconSize(QSize(20, 20))
            btn.setCheckable(True)
            btn.setProperty("class", "nav_button") 
            btn.setCursor(Qt.PointingHandCursor)
            
            self.button_texts[btn] = text
            self.nav_group.addButton(btn, btn_id)
            self.nav_layout.addWidget(btn)

        # فاصل داخل السكرول
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("background-color: #bdc3c7; margin: 10px 5px;")
        self.nav_layout.addWidget(line)

        # --- قسم الأدوات المنسدل ---
        self.btn_tools_toggle = QPushButton("Outils & Calculs")
        self.btn_tools_toggle.setIcon(qta.icon("fa5s.toolbox", color="#d4af37"))
        self.btn_tools_toggle.setIconSize(QSize(20, 20))
        self.btn_tools_toggle.setProperty("class", "nav_button")
        self.btn_tools_toggle.setCheckable(True)
        self.btn_tools_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_tools_toggle.clicked.connect(self.toggle_tools_menu)
        self.nav_layout.addWidget(self.btn_tools_toggle)

        self.tools_container = QWidget()
        self.tools_container.setObjectName("tools_container")
        self.tools_container.setVisible(False) 
        tools_layout = QVBoxLayout(self.tools_container)
        tools_layout.setContentsMargins(15, 0, 0, 0)
        tools_layout.setSpacing(2)

        # أزرار الأدوات
        self.btn_calc = QPushButton("Calculatrice Or")
        self.btn_calc.setIcon(qta.icon("fa5s.calculator", color="#d4af37"))
        self.btn_calc.setIconSize(QSize(18, 18))
        self.btn_calc.setProperty("class", "nav_button_sub")
        self.btn_calc.clicked.connect(self.open_calculator)
        tools_layout.addWidget(self.btn_calc)

        self.btn_quick_audit = QPushButton("Contrôle Caisse")
        self.btn_quick_audit.setIcon(qta.icon("fa5s.clipboard-list", color="#e67e22"))
        self.btn_quick_audit.setIconSize(QSize(18, 18))
        self.btn_quick_audit.setProperty("class", "nav_button_sub")
        self.btn_quick_audit.clicked.connect(self.open_global_audit) # استدعاء الدالة
        tools_layout.addWidget(self.btn_quick_audit)

        if self.current_user and self.current_user['role'] in ['Admin', 'Manager']:
            self.btn_zakat = QPushButton("Calculateur Zakat")
            self.btn_zakat.setIcon(qta.icon("fa5s.hand-holding-heart", color="#27ae60"))
            self.btn_zakat.setIconSize(QSize(18, 18))
            self.btn_zakat.setProperty("class", "nav_button_sub")
            self.btn_zakat.clicked.connect(self.open_zakat)
            tools_layout.addWidget(self.btn_zakat)

            self.btn_market = QPushButton("Marché (Devises)")
            self.btn_market.setIcon(qta.icon("fa5s.globe-africa", color="#3498db"))
            self.btn_market.setIconSize(QSize(18, 18))
            self.btn_market.setProperty("class", "nav_button_sub")
            self.btn_market.clicked.connect(self.open_market_tool) 
            tools_layout.addWidget(self.btn_market)

        self.nav_layout.addWidget(self.tools_container)
        
        # إضافة فراغ مرن في الأسفل لدفع العناصر للأعلى
        self.nav_layout.addStretch()

        # إعداد السكرول
        self.scroll_area.setWidget(self.nav_content)
        sidebar_main_layout.addWidget(self.scroll_area)

        # ============================================
        # 3. الجزء السفلي الثابت (Footer)
        # ============================================
        self.footer_container = QWidget()
        footer_layout = QVBoxLayout(self.footer_container)
        footer_layout.setContentsMargins(0, 5, 0, 5)
        footer_layout.setSpacing(5)

        # زر الخروج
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
        
        # زر التصغير
        self.btn_toggle = QPushButton("Réduire")
        self.btn_toggle.setIcon(qta.icon("fa5s.chevron-left", color="#b0bec5"))
        self.btn_toggle.setFlat(True)
        self.btn_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_toggle.clicked.connect(self.toggle_sidebar)
        footer_layout.addWidget(self.btn_toggle)

        sidebar_main_layout.addWidget(self.footer_container)

        self.main_layout.addWidget(self.sidebar_container)

    # داخل كلاس MainWindow

    def open_global_audit(self):
        """فتح نافذة الفحص السريع من الملف المنفصل"""
        # التأكد من عدم تكرار فتح النافذة
        if not hasattr(self, 'audit_dialog') or self.audit_dialog is None:
            self.audit_dialog = GlobalAuditDialog(self.data_manager, self.current_user, self)
        
        self.audit_dialog.show()
        self.audit_dialog.raise_()
        self.audit_dialog.activateWindow()

    def toggle_tools_menu(self):
        """إظهار أو إخفاء قائمة الأدوات الفرعية"""
        is_visible = self.tools_container.isVisible()
        self.tools_container.setVisible(not is_visible)
        
        # تحديث حالة الزر (مضغوط أم لا)
        self.btn_tools_toggle.setChecked(not is_visible)
        
        # تغيير الأيقونة للدلالة على الفتح/الغلق (اختياري)
        if not is_visible:
            self.btn_tools_toggle.setIcon(qta.icon("fa5s.angle-down", color="#d4af37"))
        else:
            self.btn_tools_toggle.setIcon(qta.icon("fa5s.angle-right", color="#d4af37"))

    def open_market_tool(self):
        """فتح واجهة الماركت"""
        self.switch_page(10)
        # إلغاء تحديد الأزرار الرئيسية لكي لا يحدث تضارب بصري
        if self.nav_group.checkedButton():
            self.nav_group.setExclusive(False)
            self.nav_group.checkedButton().setChecked(False)
            self.nav_group.setExclusive(True)

    def logout_app(self):
        confirm = QMessageBox.question(self, "Déconnexion", 
                                       "Voulez-vous vraiment vous déconnecter ?", 
                                       QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            self.close()
            os.execl(sys.executable, sys.executable, *sys.argv)

    def open_zakat(self):
        if not hasattr(self, 'zakat_dialog') or self.zakat_dialog is None:
            self.zakat_dialog = ZakatCalculatorDialog(self.data_manager, self)
        self.zakat_dialog.show()
        self.zakat_dialog.raise_()
        self.zakat_dialog.activateWindow()

    def open_calculator(self):
        if not hasattr(self, 'calc_dialog') or self.calc_dialog is None:
            self.calc_dialog = GoldCalculatorDialog(self)
        self.calc_dialog.show()
        self.calc_dialog.raise_()
        self.calc_dialog.activateWindow()

    def toggle_sidebar(self):
        # تحديد العرض المستهدف بناءً على حالة التوسيع الحالية ومستوى الزووم
        if self.is_sidebar_expanded:
            # إذا كانت مفتوحة، نريد إغلاقها (الحجم الصغير)
            target_width = self.sidebar_compact_width 
        else:
            # إذا كانت مغلقة، نريد فتحها (الحجم الكامل)
            target_width = self.sidebar_full_width

        # 1. إعداد وتشغيل أنيمشن العرض (Minimum Width)
        self.anim = QPropertyAnimation(self.sidebar_container, b"minimumWidth")
        self.anim.setDuration(250) # مدة الحركة 250 ملي ثانية
        self.anim.setEndValue(target_width)
        self.anim.setEasingCurve(QEasingCurve.InOutQuad)
        self.anim.start()

        # 2. إعداد وتشغيل أنيمشن العرض الأقصى (Maximum Width)
        # ضروري لضمان عدم بقاء الإطار عالقاً
        self.anim_max = QPropertyAnimation(self.sidebar_container, b"maximumWidth")
        self.anim_max.setDuration(250)
        self.anim_max.setEndValue(target_width)
        self.anim_max.start()

        # 3. التعامل مع النصوص والأيقونات
        if self.is_sidebar_expanded:
            # --- حالة الإغلاق (التحول إلى أيقونات فقط) ---
            self.lbl_title.hide() # إخفاء العنوان الرئيسي
            self.btn_toggle.setIcon(qta.icon("fa5s.chevron-right", color="#b0bec5"))
            
            # إخفاء نصوص أزرار التنقل وتفعيل التلميحات (Tooltips)
            for btn in self.nav_group.buttons():
                btn.setText("")
                if btn in self.button_texts:
                    btn.setToolTip(self.button_texts[btn])
            
            # زر الآلة الحاسبة
            self.btn_calc.setText("")
            if self.btn_calc in self.button_texts:
                self.btn_calc.setToolTip(self.button_texts[self.btn_calc])
            
            # زر الزكاة (تحقق من وجوده أولاً)
            if hasattr(self, 'btn_zakat') and self.btn_zakat:
                self.btn_zakat.setText("")
                if self.btn_zakat in self.button_texts:
                    self.btn_zakat.setToolTip(self.button_texts[self.btn_zakat])
            
            # زر الخروج
            self.btn_logout.setText("")
            if self.btn_logout in self.button_texts:
                self.btn_logout.setToolTip(self.button_texts[self.btn_logout])

        else:
            # --- حالة الفتح (إظهار النصوص) ---
            self.lbl_title.show()
            self.btn_toggle.setIcon(qta.icon("fa5s.chevron-left", color="#b0bec5"))
            
            # استعادة نصوص الأزرار وإلغاء التلميحات (لأن النص ظاهر)
            for btn in self.nav_group.buttons():
                if btn in self.button_texts:
                    btn.setText(self.button_texts[btn])
                btn.setToolTip("")
            
            # زر الآلة الحاسبة
            if self.btn_calc in self.button_texts:
                self.btn_calc.setText(self.button_texts[self.btn_calc])
            self.btn_calc.setToolTip("")
            
            # زر الزكاة
            if hasattr(self, 'btn_zakat') and self.btn_zakat:
                if self.btn_zakat in self.button_texts:
                    self.btn_zakat.setText(self.button_texts[self.btn_zakat])
                self.btn_zakat.setToolTip("")
            
            # زر الخروج
            if self.btn_logout in self.button_texts:
                self.btn_logout.setText(self.button_texts[self.btn_logout])
            self.btn_logout.setToolTip("")

        # 4. عكس الحالة الحالية
        self.is_sidebar_expanded = not self.is_sidebar_expanded

    def _init_placeholders(self):
        # زيادة العدد لاستيعاب الصفحة رقم 10
        for i in range(12):
            label = QLabel(f"Chargement de la page {i}...")
            label.setAlignment(Qt.AlignCenter)
            self.content_area.addWidget(label)


    def open_product_history(self, search_text):
        """تستقبل طلب البحث من صفحة المخزون وتفتح السجل"""
        # 1. الانتقال لصفحة السجل (رقم 9)
        self.switch_page(9)
        
        # 2. تحديث الزر الجانبي ليظهر كمحدد
        if self.nav_group.button(9):
            self.nav_group.button(9).setChecked(True)

        # 3. الوصول للكائن الخاص بصفحة السجل
        history_widget = self.loaded_pages.get(9)
        
        if history_widget:
            # 4. وضع النص في مربع البحث وتشغيل الفلترة
            history_widget.search_input.setText(search_text)
            history_widget.apply_local_filter()

    def _load_page(self, page_id):
        if page_id in self.loaded_pages:
            return self.loaded_pages[page_id]

        widget = None
        
        if page_id == 0: widget = DashboardView(self.data_manager)
        elif page_id == 1:
            widget = InventoryView(self.data_manager)
            widget.request_history.connect(self.open_product_history)
        elif page_id == 2: widget = SalesView(self.data_manager, self.current_user)
        elif page_id == 3:
            tabs = QTabWidget()
            tabs.addTab(ClientsTab(self.data_manager), "Clients")
            tabs.addTab(SuppliersView(self.data_manager), "Fournisseurs & Artisans")
            widget = tabs
        elif page_id == 4:
            from .widgets.services.repairs_view import RepairsView
            from .widgets.services.artisans_tab import ArtisansTab 
            tabs = QTabWidget()
            tabs.addTab(RepairsView(self.data_manager), "Liste des Réparations")
            tabs.addTab(ArtisansTab(self.data_manager), "Gestion des Artisans")
            widget = tabs
        elif page_id == 5:
            from .widgets.finance.cashbox_view import CashBoxView
            from .widgets.finance.expenses_view import ExpensesView
            from .widgets.finance.treasury_dashboard import TreasuryDashboard
            tabs = QTabWidget()
            tabs.addTab(TreasuryDashboard(self.data_manager), "📊 Vue d'ensemble (Soldes)")
            tabs.addTab(CashBoxView(self.data_manager), "Journal de Caisse")
            tabs.addTab(ExpensesView(self.data_manager), "Dépenses & Charges")
            widget = tabs
        elif page_id == 6:
            from .widgets.master_data.metals_tab import MetalsTab
            from .widgets.master_data.categories_tab import CategoriesTab
            from .widgets.master_data.locations_tab import LocationsTab
            from .widgets.master_data.currencies_tab import CurrenciesTab
            from .widgets.master_data.treasury_locations_tab import TreasuryLocationsTab
            from .widgets.master_data.expense_categories_tab import ExpenseCategoriesTab
            tabs = QTabWidget()
            tabs.addTab(MetalsTab(self.data_manager), "Types de Métaux")
            tabs.addTab(CategoriesTab(self.data_manager), "Catégories (Produits)")
            tabs.addTab(LocationsTab(self.data_manager), "Emplacements (Stock)")
            tabs.addTab(CurrenciesTab(self.data_manager), "Devises (Change)")
            tabs.addTab(TreasuryLocationsTab(self.data_manager), "Coffres & Caisses")
            tabs.addTab(ExpenseCategoriesTab(self.data_manager), "Catégories Dépenses")
            widget = tabs
        elif page_id == 7: widget = SettingsTab(self.data_manager)
        elif page_id == 8: widget = ReportsView(self.data_manager)
        
        elif page_id == 9: # History
            from .widgets.history.global_history_view import GlobalHistoryView
            widget = GlobalHistoryView(self.data_manager)
            
        elif page_id == 10: # [NEW] Market (Tools)
            # تم تصحيح المسار هنا ليشير إلى المجلد tools
            from .tools.market_view import MarketView
            widget = MarketView(self.data_manager)

        if widget:
            old_widget = self.content_area.widget(page_id)
            self.content_area.removeWidget(old_widget)
            self.content_area.insertWidget(page_id, widget)
            self.loaded_pages[page_id] = widget
            return widget
        
        return None

    def switch_page(self, page_id):
        try:
            widget = self._load_page(page_id)
            self.content_area.setCurrentIndex(page_id)
            
            # استدعاء دالة التحديث الذكية
            self.trigger_refresh(widget)

        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Erreur lors du chargement de la page {page_id}:\n{e}")
            logging.error(f"Page Load Error: {e}", exc_info=True)

    def trigger_refresh(self, widget):
        """تحديث البيانات في الصفحة الحالية أو التبويب النشط"""
        if not widget:
            return

        # 1. إذا كان الودجت يحتوي على تبويبات (QTabWidget)
        if isinstance(widget, QTabWidget):
            current_tab = widget.currentWidget()
            self.trigger_refresh(current_tab) # تحديث التبويب النشط
            
            # محاولة فك الربط القديم بأمان تام
            try:
                # نفحص إن كان هناك أي مستقبل للإشارة قبل محاولة فصلها
                widget.currentChanged.disconnect()
            except (TypeError, RuntimeError):
                # نتجاهل الخطأ إذا لم تكن الإشارة متصلة أصلاً
                pass
                
            # إعادة الربط
            widget.currentChanged.connect(lambda: self.trigger_refresh(widget.currentWidget()))
            return

        # 2. البحث عن دوال التحديث المتاحة في الصفحة
        refresh_methods = ['refresh_data', 'refresh_all_data', 'load_data', 'reset_and_load', 'load_inventory_data']
        
        for method_name in refresh_methods:
            if hasattr(widget, method_name):
                method = getattr(widget, method_name)
                # حالة خاصة للمخزون
                if method_name == 'reset_and_load' and hasattr(widget, 'load_combos'):
                    widget.load_combos()
                
                method()
                return