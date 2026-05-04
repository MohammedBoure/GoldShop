# ui/tools/virtual_numpad.py

from PySide6.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QLineEdit, QGridLayout, QPushButton, QHBoxLayout, QSizePolicy
)
from PySide6.QtCore import Qt, QTimer

class VirtualNumpad(QDialog):
    # 🟢 أضفنا parameter جديد: allow_leading_zero=True
    def __init__(self, title="Saisie Numérique", mode="dialog", target_widget=None, allow_decimal=True, allow_leading_zero=True, initial_value="", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setProperty("is_numpad", True)
        self.setFocusPolicy(Qt.StrongFocus)
        self._close_text_keyboard()
        
        self.apply_size()
        self.setStyleSheet("QDialog { background-color: #ecf0f1; }")
        
        self.mode = mode
        self.target_widget = target_widget
        self.allow_decimal = allow_decimal
        self.allow_leading_zero = allow_leading_zero  # 🟢 حفظ الخاصية الجديدة
        
        if self.mode == "direct" and self.target_widget:
            if hasattr(self.target_widget, 'text'):
                initial_value = self.target_widget.text()
            elif hasattr(self.target_widget, 'value'):
                initial_value = self.target_widget.value()

        if isinstance(initial_value, float):
            self.value = f"{initial_value:.3f}".rstrip('0').rstrip('.')
        else:
            self.value = str(initial_value).replace(',', '.') 
            
        self.is_new_entry = True if self.value else False 
        
        self.init_ui()

    def _close_text_keyboard(self):
        try:
            from ui.tools.virtual_keyboard import VirtualKeyboardDialog

            keyboard = VirtualKeyboardDialog._instance
            if keyboard and keyboard.isVisible():
                keyboard.close()
        except RuntimeError:
            pass

    def apply_size(self):
        screen = QApplication.primaryScreen().availableGeometry()
        width = min(450, max(320, int(screen.width() * 0.44)))
        height = min(550, max(360, int(screen.height() * 0.52)))
        self.setMinimumSize(min(320, width), min(360, height))
        self.resize(width, height)

    def sync_keyboard_space(self):
        self.apply_size()

    def release_keyboard_space(self):
        pass

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.apply_size)
        QTimer.singleShot(0, lambda: self.setFocus(Qt.OtherFocusReason))

    def hideEvent(self, event):
        try:
            self.release_keyboard_space()
            super().hideEvent(event)
        except RuntimeError:
            pass

    def closeEvent(self, event):
        try:
            self.release_keyboard_space()
            super().closeEvent(event)
        except RuntimeError:
            pass

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        self.display = QLineEdit()
        self.display.setReadOnly(True)
        self.display.setProperty("is_numpad", True)
        self.display.setFocusPolicy(Qt.NoFocus)
        self.display.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.display.setStyleSheet("""
            QLineEdit {
                font-size: 36px; font-weight: bold; color: #2c3e50;
                background-color: white; border: 2px solid #bdc3c7; 
                border-radius: 8px; padding: 10px;
            }
        """)
        
        # 🟢 إذا كان يقبل الصفر في البداية، فالفارغ يظهر فارغاً وليس 0
        default_display = "" if self.allow_leading_zero else "0"
        self.display.setText(self.value if self.value else default_display)
        layout.addWidget(self.display)
        
        grid = QGridLayout()
        grid.setSpacing(10)
        
        buttons = [
            ('7', 0, 0), ('8', 0, 1), ('9', 0, 2),
            ('4', 1, 0), ('5', 1, 1), ('6', 1, 2),
            ('1', 2, 0), ('2', 2, 1), ('3', 2, 2),
            ('C', 3, 0), ('0', 3, 1), ('.', 3, 2)
        ]
        
        btn_style = """
            QPushButton { 
                background-color: #ffffff; border: 2px solid #dcdde1; 
                border-radius: 10px; font-size: 32px; font-weight: bold; color: #2c3e50; 
            }
            QPushButton:pressed { background-color: #bdc3c7; }
        """
        
        for text, row, col in buttons:
            if text == '.' and not self.allow_decimal: 
                continue 
                
            btn = QPushButton(text)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            btn.setStyleSheet(btn_style)
            
            if text == 'C':
                btn.setStyleSheet(btn_style.replace("#ffffff", "#e74c3c").replace("#2c3e50", "white"))
                btn.clicked.connect(self.clear_display)
            else:
                btn.clicked.connect(lambda checked, t=text: self.append_char(t))
                
            grid.addWidget(btn, row, col)
            
        layout.addLayout(grid, stretch=1)
        
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(15)
        
        btn_backspace = QPushButton("⌫ Effacer")
        btn_backspace.setFocusPolicy(Qt.NoFocus)
        btn_backspace.setFixedHeight(70)
        btn_backspace.setStyleSheet("""
            QPushButton { background-color: #f39c12; color: white; font-weight: bold; font-size: 20px; border-radius: 8px; }
            QPushButton:pressed { background-color: #d68910; }
        """)
        btn_backspace.clicked.connect(self.backspace)
        
        btn_enter_text = "Fermer" if self.mode == "direct" else "✔ Valider"
        btn_enter = QPushButton(btn_enter_text)
        btn_enter.setFocusPolicy(Qt.NoFocus)
        btn_enter.setFixedHeight(70)
        btn_enter.setStyleSheet("""
            QPushButton { background-color: #27ae60; color: white; font-weight: bold; font-size: 20px; border-radius: 8px; }
            QPushButton:pressed { background-color: #219150; }
        """)
        btn_enter.clicked.connect(self.accept)
        
        bottom_layout.addWidget(btn_backspace)
        bottom_layout.addWidget(btn_enter)
        layout.addLayout(bottom_layout)

    def keyPressEvent(self, event):
        key = event.key()
        text = event.text()

        if Qt.Key_0 <= key <= Qt.Key_9:
            self.append_char(text)
        elif text in ['.', ',']:
            if self.allow_decimal:
                self.append_char('.')
        elif key == Qt.Key_Backspace:
            self.backspace()
        elif key == Qt.Key_Delete:
            self.clear_display()
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            self.accept()
        elif key == Qt.Key_Escape:
            self.reject()
        else:
            super().keyPressEvent(event)

    def _sync_with_target(self):
        if self.mode == "direct" and self.target_widget:
            # 🟢 التعامل مع القيمة الفارغة بشكل صحيح
            val_to_set = self.value
            if not val_to_set or val_to_set == '.':
                val_to_set = "" if self.allow_leading_zero else "0"
            
            if hasattr(self.target_widget, 'setText'):
                self.target_widget.setText(val_to_set)
            elif hasattr(self.target_widget, 'setValue'):
                try:
                    # القيمة الرقمية البحتة (للـ SpinBox مثلاً) ستتجاهل الصفر تلقائياً
                    self.target_widget.setValue(float(val_to_set) if val_to_set else 0.0)
                except ValueError:
                    pass

    def append_char(self, char):
        if self.is_new_entry:
            self.value = ""
            self.is_new_entry = False

        if char == '.' and '.' in self.value: 
            return
            
        if char == '.' and not self.value:
            self.value = "0"
            
        # 🟢 الشرط المعدّل: يحذف الصفر الأول فقط إذا كانت الخاصية allow_leading_zero غير مفعلة
        if not self.allow_leading_zero and self.value == "0" and char != '.':
            self.value = char
        else:
            self.value += char
            
        self.display.setText(self.value)
        self._sync_with_target() 

    def clear_display(self): 
        self.value = ""
        self.is_new_entry = False
        # 🟢 التفريغ يترك الحقل فارغاً إذا كان يدعم الصفر
        self.display.setText("" if self.allow_leading_zero else "0")
        self._sync_with_target() 

    def backspace(self): 
        if self.is_new_entry:
            self.is_new_entry = False
            
        self.value = self.value[:-1]
        
        # 🟢 إذا أصبح الحقل فارغاً نظهر فراغ أو 0 حسب الإعداد
        if not self.value:
            self.display.setText("" if self.allow_leading_zero else "0")
        else:
            self.display.setText(self.value)
            
        self._sync_with_target()

    def get_value(self): 
        if not self.value or self.value == '.':
            return "" if self.allow_leading_zero else "0"
        return self.value
