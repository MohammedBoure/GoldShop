# ui/tools/table_display_filter.py

from PySide6.QtCore import QObject, QEvent, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QHeaderView,
    QTableView,
)


_CONFIGURED_PROP = "_goldshop_full_table_display_configured"
_MODEL_ID_PROP = "_goldshop_full_table_display_model_id"
_RESIZE_PENDING_PROP = "_goldshop_full_table_display_resize_pending"
_OPT_OUT_PROP = "goldshop_table_auto_width_disabled"


class GlobalTableDisplayFilter(QObject):
    """Applies one global table policy: full-width columns with horizontal scrolling."""

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Polish, QEvent.Show) and isinstance(obj, QTableView):
            configure_table_display(obj)
        return super().eventFilter(obj, event)


def configure_table_display(table: QTableView) -> None:
    if table.property(_OPT_OUT_PROP):
        return

    table.setWordWrap(False)
    table.setTextElideMode(Qt.ElideNone)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    table.setSizeAdjustPolicy(QAbstractScrollArea.AdjustIgnored)

    header = table.horizontalHeader()
    if header:
        header.setStretchLastSection(False)
        header.setDefaultSectionSize(max(header.defaultSectionSize(), 110))
        header.setMinimumSectionSize(max(header.minimumSectionSize(), 70))
        header.setResizeContentsPrecision(-1)
        header.setSectionResizeMode(QHeaderView.ResizeToContents)

    if not table.property(_CONFIGURED_PROP):
        table.setProperty(_CONFIGURED_PROP, True)

    _connect_model_signals(table)
    schedule_table_resize(table)


def _connect_model_signals(table: QTableView) -> None:
    model = table.model()
    if model is None:
        return

    model_id = str(id(model))
    if table.property(_MODEL_ID_PROP) == model_id:
        return

    table.setProperty(_MODEL_ID_PROP, model_id)
    for signal_name in ("dataChanged", "rowsInserted", "columnsInserted", "modelReset", "layoutChanged"):
        signal = getattr(model, signal_name, None)
        if signal is not None:
            signal.connect(lambda *_, table=table: schedule_table_resize(table))


def schedule_table_resize(table: QTableView) -> None:
    try:
        if table.property(_RESIZE_PENDING_PROP):
            return

        table.setProperty(_RESIZE_PENDING_PROP, True)
        QTimer.singleShot(0, lambda table=table: _resize_table_columns(table))
    except RuntimeError:
        pass


def _resize_table_columns(table: QTableView) -> None:
    try:
        table.setProperty(_RESIZE_PENDING_PROP, False)
        if table.property(_OPT_OUT_PROP):
            return

        header = table.horizontalHeader()
        if header:
            header.setStretchLastSection(False)
            header.setSectionResizeMode(QHeaderView.ResizeToContents)
        table.resizeColumnsToContents()
    except RuntimeError:
        pass
