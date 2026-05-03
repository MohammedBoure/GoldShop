# ui/tools/responsive_dialog.py

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog


_QWIDGETSIZE_MAX = 16777215


def apply_responsive_dialog(
    dialog: QDialog,
    *,
    min_width: int = 900,
    min_height: int = 650,
    width_fraction: float = 0.98,
    height_fraction: float = 0.96,
    maximized: bool = True,
) -> None:
    dialog.setProperty("_goldshop_responsive_dialog", True)
    dialog.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
    dialog.setWindowFlag(Qt.WindowMinimizeButtonHint, True)
    dialog.setSizeGripEnabled(True)
    fit_responsive_dialog(
        dialog,
        min_width=min_width,
        min_height=min_height,
        width_fraction=width_fraction,
        height_fraction=height_fraction,
        maximized=maximized,
    )
    QTimer.singleShot(
        0,
        lambda: fit_responsive_dialog(
            dialog,
            min_width=min_width,
            min_height=min_height,
            width_fraction=width_fraction,
            height_fraction=height_fraction,
            maximized=maximized,
        ),
    )


def fit_responsive_dialog(
    dialog: QDialog,
    *,
    min_width: int = 900,
    min_height: int = 650,
    width_fraction: float = 0.98,
    height_fraction: float = 0.96,
    maximized: bool = True,
) -> None:
    try:
        available = _available_geometry(dialog)
        max_width = max(320, int(available.width() * width_fraction))
        max_height = max(280, int(available.height() * height_fraction))

        dialog.setMaximumSize(_QWIDGETSIZE_MAX, _QWIDGETSIZE_MAX)
        dialog.setMinimumSize(min(min_width, max_width), min(min_height, max_height))

        if maximized:
            if not dialog.isMaximized():
                width = min(max(dialog.width(), dialog.minimumWidth()), max_width)
                height = min(max(dialog.height(), dialog.minimumHeight()), max_height)
                dialog.resize(width, height)
                frame = dialog.frameGeometry()
                frame.moveCenter(available.center())
                dialog.move(frame.topLeft())
            dialog.setWindowState(dialog.windowState() | Qt.WindowMaximized)
            return

        width = min(max(dialog.width(), dialog.minimumWidth()), max_width)
        height = min(max(dialog.height(), dialog.minimumHeight()), max_height)
        dialog.resize(width, height)
        frame = dialog.frameGeometry()
        frame.moveCenter(available.center())
        dialog.move(frame.topLeft())
    except RuntimeError:
        pass


def _available_geometry(dialog: QDialog):
    screen = dialog.screen() or QApplication.primaryScreen()
    if screen is None:
        return QRect(0, 0, 1024, 768)
    return screen.availableGeometry()
