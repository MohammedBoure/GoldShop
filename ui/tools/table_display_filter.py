# ui/tools/table_display_filter.py

from PySide6.QtCore import QObject, QEvent, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QHeaderView,
    QScroller,
    QScrollerProperties,
    QTableView,
)


_CONFIGURED_PROP = "_goldshop_full_table_display_configured"
_SCROLLER_CONFIGURED_PROP = "_goldshop_table_scroller_configured"
_MODEL_ID_PROP = "_goldshop_full_table_display_model_id"
_RESIZE_PENDING_PROP = "_goldshop_full_table_display_resize_pending"
_OPT_OUT_PROP = "goldshop_table_auto_width_disabled"
_SCROLL_OPT_OUT_PROP = "goldshop_table_touch_scroll_disabled"


class GlobalTableDisplayFilter(QObject):
    """Applies the global table policy for touch-friendly data tables."""

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Polish, QEvent.Show) and isinstance(obj, QTableView):
            configure_table_display(obj)
        return super().eventFilter(obj, event)


def configure_table_display(table: QTableView) -> None:
    configure_table_scrolling(table)

    if table.property(_OPT_OUT_PROP):
        return

    table.setWordWrap(False)
    table.setTextElideMode(Qt.ElideNone)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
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


def configure_table_scrolling(table: QTableView) -> None:
    """Enable smooth kinetic scrolling for any table-like view."""

    if table.property(_SCROLL_OPT_OUT_PROP):
        return

    table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

    viewport = table.viewport()
    if viewport is None or viewport.property(_SCROLLER_CONFIGURED_PROP):
        return

    QScroller.grabGesture(viewport, QScroller.TouchGesture)
    QScroller.grabGesture(viewport, QScroller.LeftMouseButtonGesture)

    scroller = QScroller.scroller(viewport)
    props = scroller.scrollerProperties()
    props.setScrollMetric(
        QScrollerProperties.ScrollMetric.VerticalOvershootPolicy,
        QScrollerProperties.OvershootPolicy.OvershootAlwaysOff,
    )
    props.setScrollMetric(
        QScrollerProperties.ScrollMetric.HorizontalOvershootPolicy,
        QScrollerProperties.OvershootPolicy.OvershootAlwaysOff,
    )
    props.setScrollMetric(QScrollerProperties.ScrollMetric.DragStartDistance, 0.001)
    scroller.setScrollerProperties(props)

    viewport.setProperty(_SCROLLER_CONFIGURED_PROP, True)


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
