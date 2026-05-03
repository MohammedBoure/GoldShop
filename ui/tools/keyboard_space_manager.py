from dataclasses import dataclass

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtWidgets import QApplication, QDialog, QWidget


_QWIDGETSIZE_MAX = 16777215


@dataclass
class KeyboardSpaceToken:
    target: QWidget
    geometry: QRect
    window_state: Qt.WindowStates
    minimum_size: QSize
    maximum_size: QSize
    valid: bool = True


def reserve_keyboard_space(
    keyboard: QWidget,
    target: QWidget | None = None,
    *,
    gap: int = 8,
    min_target_height: int = 240,
) -> KeyboardSpaceToken | None:
    target = target or find_keyboard_target(keyboard)
    if target is None or not _is_valid_widget(target):
        return None

    available = _available_geometry(keyboard, target)
    token = KeyboardSpaceToken(
        target=target,
        geometry=target.geometry(),
        window_state=target.windowState(),
        minimum_size=target.minimumSize(),
        maximum_size=target.maximumSize(),
    )
    keyboard_height = _effective_keyboard_height(keyboard, available)
    usable_height = max(min_target_height, available.height() - keyboard_height - gap)
    usable_height = min(usable_height, available.height())
    target_geometry = _target_geometry_for_keyboard(token, available, usable_height, min_target_height)

    try:
        target.setProperty("_goldshop_keyboard_space_reserved", True)
        target.setMaximumSize(_QWIDGETSIZE_MAX, _QWIDGETSIZE_MAX)
        target.setMinimumSize(
            min(token.minimum_size.width(), target_geometry.width()),
            min(token.minimum_size.height(), target_geometry.height()),
        )

        if token.window_state & (Qt.WindowMaximized | Qt.WindowFullScreen):
            target.showNormal()

        target.setGeometry(target_geometry)
    except RuntimeError:
        token.valid = False
        return None

    return token


def restore_keyboard_space(token: KeyboardSpaceToken | None) -> None:
    if token is None or not token.valid:
        return

    token.valid = False
    target = token.target
    if not _is_valid_widget(target):
        return

    try:
        target.setProperty("_goldshop_keyboard_space_reserved", False)
        target.setMinimumSize(token.minimum_size)
        target.setMaximumSize(token.maximum_size)
        target.setGeometry(token.geometry)

        if token.window_state & Qt.WindowFullScreen:
            target.showFullScreen()
        elif token.window_state & Qt.WindowMaximized:
            target.showMaximized()
        else:
            target.setWindowState(token.window_state)
    except RuntimeError:
        pass


def position_keyboard_at_bottom(keyboard: QWidget, *, gap: int = 0) -> None:
    if not _is_valid_widget(keyboard):
        return

    available = _available_geometry(keyboard)
    x = available.x() + max(0, (available.width() - keyboard.width()) // 2)
    y = available.y() + max(0, available.height() - keyboard.height() - gap)
    keyboard.move(x, y)


def find_keyboard_target(keyboard: QWidget) -> QWidget | None:
    parent = keyboard.parentWidget()
    if parent is not None and _is_valid_widget(parent):
        window = parent.window()
        if _is_usable_target(window, keyboard):
            return window

    active = QApplication.activeModalWidget() or QApplication.activeWindow()
    if _is_usable_target(active, keyboard):
        return active

    return None


def _available_geometry(keyboard: QWidget, target: QWidget | None = None) -> QRect:
    screen = None
    if target is not None and _is_valid_widget(target):
        screen = target.screen()
    if screen is None and _is_valid_widget(keyboard):
        screen = keyboard.screen()
    if screen is None:
        screen = QApplication.primaryScreen()
    if screen is None:
        return QRect(0, 0, 1024, 768)
    return screen.availableGeometry()


def _effective_keyboard_height(keyboard: QWidget, available: QRect) -> int:
    size_hint = keyboard.sizeHint()
    height = max(keyboard.height(), size_hint.height())
    if height <= 0:
        height = int(available.height() * 0.35)
    return min(height, max(180, int(available.height() * 0.62)))


def _target_geometry_for_keyboard(
    token: KeyboardSpaceToken,
    available: QRect,
    usable_height: int,
    min_target_height: int,
) -> QRect:
    if _should_fill_keyboard_area(token, available):
        return QRect(available.x(), available.y(), available.width(), usable_height)

    original = token.geometry
    width = min(max(original.width(), 320), available.width())
    height = min(max(original.height(), min_target_height), usable_height)
    x = available.x() + max(0, (available.width() - width) // 2)
    y = available.y() + max(0, (usable_height - height) // 2)
    return QRect(x, y, width, height)


def _should_fill_keyboard_area(token: KeyboardSpaceToken, available: QRect) -> bool:
    if token.window_state & (Qt.WindowMaximized | Qt.WindowFullScreen):
        return True

    target = token.target
    try:
        if target.property("_goldshop_responsive_dialog"):
            return True
    except RuntimeError:
        pass

    original = token.geometry
    return (
        original.width() >= available.width() * 0.72
        or original.height() >= available.height() * 0.68
    )


def _is_usable_target(target: QWidget | None, keyboard: QWidget) -> bool:
    if target is None or target == keyboard:
        return False
    if not _is_valid_widget(target):
        return False
    if target.property("is_vkb"):
        return False
    return target.isWindow() and isinstance(target, QDialog)


def _is_valid_widget(widget: QWidget | None) -> bool:
    if widget is None:
        return False
    try:
        import shiboken6

        return shiboken6.isValid(widget)
    except ImportError:
        return True
    except RuntimeError:
        return False
