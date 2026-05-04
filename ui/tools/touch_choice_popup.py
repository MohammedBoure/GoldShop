from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScroller,
    QVBoxLayout,
    QWidget,
)
import qtawesome as qta


class TouchChoicePopup(QFrame):
    picked = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._anchor = None
        self._choices = []
        self._event_filter_installed = False
        self._vkb = None

        self.setObjectName("touchChoicePopup")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.hide()

        self.setStyleSheet(
            """
            QFrame#touchChoicePopup {
                background: #ffffff;
                border: 2px solid #3498db;
                border-radius: 8px;
            }
            QLabel {
                color: #2c3e50;
                font-size: 14px;
                font-weight: bold;
            }
            QLineEdit {
                background: #f8fafc;
                border: 2px solid #bdc3c7;
                border-radius: 8px;
                color: #2c3e50;
                font-size: 16px;
                font-weight: bold;
                padding: 4px 12px;
            }
            QListWidget {
                background: #ffffff;
                border: 1px solid #d9e2ec;
                border-radius: 8px;
                color: #2c3e50;
                font-size: 17px;
                font-weight: bold;
                outline: 0;
            }
            QListWidget::item {
                border-bottom: 1px solid #edf2f7;
                padding: 10px 12px;
            }
            QListWidget::item:selected {
                background: #e8f4fd;
                color: #1f5f8b;
            }
            QPushButton {
                background: #ecf0f1;
                border: 1px solid #bdc3c7;
                border-radius: 8px;
            }
            QPushButton:pressed {
                background: #d9e2ec;
            }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(6)

        self.title_label = QLabel()
        title_row.addWidget(self.title_label, 1)

        self.close_button = QPushButton()
        self.close_button.setIcon(qta.icon("fa5s.times", color="#2c3e50"))
        self.close_button.setFixedSize(38, 38)
        self.close_button.setFocusPolicy(Qt.NoFocus)
        self.close_button.clicked.connect(self.hide)
        title_row.addWidget(self.close_button)
        root.addLayout(title_row)

        search_row = QHBoxLayout()
        search_row.setContentsMargins(0, 0, 0, 0)
        search_row.setSpacing(6)

        self.search_bar = QLineEdit()
        self.search_bar.setFixedHeight(44)
        self.search_bar.setPlaceholderText("Rechercher...")
        self.search_bar.textChanged.connect(self._populate)
        search_row.addWidget(self.search_bar, 1)

        self.keyboard_button = QPushButton()
        self.keyboard_button.setIcon(qta.icon("fa5s.keyboard", color="#2c3e50"))
        self.keyboard_button.setFixedSize(44, 44)
        self.keyboard_button.setFocusPolicy(Qt.NoFocus)
        self.keyboard_button.clicked.connect(self._show_keyboard)
        search_row.addWidget(self.keyboard_button)
        root.addLayout(search_row)

        self.list_widget = QListWidget()
        self.list_widget.setFocusPolicy(Qt.NoFocus)
        self.list_widget.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list_widget.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list_widget.itemClicked.connect(self._select_item)
        QScroller.grabGesture(self.list_widget.viewport(), QScroller.TouchGesture)
        root.addWidget(self.list_widget, 1)

    def show_for(self, anchor, title, choices, current_value=None, filter_text=""):
        self._anchor = anchor
        self._choices = [(str(text), value) for text, value in choices if str(text).strip()]
        self.title_label.setText(title)

        self.search_bar.blockSignals(True)
        self.search_bar.setText(filter_text)
        self.search_bar.blockSignals(False)
        self._populate(filter_text)
        self._mark_current(current_value)
        self._position_for_anchor()
        self.show()
        self.raise_()
        self.search_bar.setFocus(Qt.PopupFocusReason)
        self._install_event_filter()

    def reposition(self):
        if self.isVisible():
            self._position_for_anchor()

    def _populate(self, text=""):
        needle = text.strip().lower()
        self.list_widget.clear()

        count = 0
        for label, value in self._choices:
            if needle and needle not in label.lower():
                continue
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, value)
            item.setSizeHint(QSize(0, 54))
            self.list_widget.addItem(item)
            count += 1

        if count == 0:
            item = QListWidgetItem("Aucun resultat")
            item.setFlags(Qt.NoItemFlags)
            item.setSizeHint(QSize(0, 54))
            self.list_widget.addItem(item)

    def _mark_current(self, current_value):
        if current_value is None:
            self.list_widget.setCurrentRow(-1)
            return

        for row in range(self.list_widget.count()):
            item = self.list_widget.item(row)
            if item.data(Qt.UserRole) == current_value:
                self.list_widget.setCurrentRow(row)
                self.list_widget.scrollToItem(item, QAbstractItemView.PositionAtCenter)
                return

        self.list_widget.setCurrentRow(-1)

    def _select_item(self, item):
        value = item.data(Qt.UserRole)
        if value is None:
            return
        self.hide()
        self.picked.emit(value)

    def _show_keyboard(self):
        try:
            from ui.tools.virtual_keyboard import KeyboardFocusTracker, VirtualKeyboardDialog

            self.search_bar.setFocus(Qt.OtherFocusReason)
            KeyboardFocusTracker.last_input_widget = self.search_bar
            if self._vkb is None:
                self._vkb = VirtualKeyboardDialog(self.window() or self.parentWidget())
            self._vkb.show()
            self._vkb.raise_()
        except RuntimeError:
            self._vkb = None

    def _close_keyboard(self):
        try:
            if self._vkb and self._vkb.isVisible():
                self._vkb.close()
        except RuntimeError:
            pass
        self._vkb = None

    def _is_keyboard_widget(self, obj):
        widget = obj if isinstance(obj, QWidget) else None
        while widget is not None:
            try:
                if widget.property("is_vkb"):
                    return True
                widget = widget.parentWidget()
            except RuntimeError:
                return True
        return False

    def _position_for_anchor(self):
        parent = self.parentWidget()
        anchor = self._anchor
        if parent is None or anchor is None:
            return

        parent_rect = parent.rect()
        anchor_top = anchor.mapTo(parent, QPoint(0, 0))
        anchor_bottom = anchor.mapTo(parent, QPoint(0, anchor.height()))

        width = min(max(anchor.width(), 380), max(260, parent_rect.width() - 16))
        height = min(420, max(240, parent_rect.height() - 16))

        x = min(max(8, anchor_top.x()), max(8, parent_rect.width() - width - 8))
        y = anchor_bottom.y() + 6
        if y + height > parent_rect.height() - 8:
            y = max(8, anchor_top.y() - height - 6)

        self.setGeometry(x, y, width, height)

    def _install_event_filter(self):
        if self._event_filter_installed:
            return
        app = QApplication.instance()
        if app:
            app.installEventFilter(self)
            self._event_filter_installed = True

    def _remove_event_filter(self):
        if not self._event_filter_installed:
            return
        app = QApplication.instance()
        if app:
            app.removeEventFilter(self)
        self._event_filter_installed = False

    def hideEvent(self, event):
        self._remove_event_filter()
        self._close_keyboard()
        super().hideEvent(event)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonPress and self.isVisible():
            if self._is_keyboard_widget(obj):
                return False

            global_pos = None
            if hasattr(event, "globalPosition"):
                global_pos = event.globalPosition().toPoint()
            elif hasattr(event, "globalPos"):
                global_pos = event.globalPos()

            if global_pos is not None:
                if self.rect().contains(self.mapFromGlobal(global_pos)):
                    return False
                if self._anchor and self._anchor.rect().contains(self._anchor.mapFromGlobal(global_pos)):
                    return False
                self.hide()

        if event.type() == QEvent.Resize and obj == self.parentWidget():
            self.reposition()

        return super().eventFilter(obj, event)
