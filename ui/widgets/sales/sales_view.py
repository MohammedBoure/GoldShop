# ui/widgets/sales/sales_view.py

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QStackedWidget, QMessageBox, QLabel
)
from ui.deferred_loading import defer_initial_load

class SalesView(QWidget):
    def __init__(self, manager, current_user):
        super().__init__()
        self.manager = manager
        self.current_user = current_user
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack)
        
        self.start_widget = None
        self.pos_widget = None
        self.loading_widget = QLabel("Chargement du point de vente...")
        self.loading_widget.setStyleSheet("font-size: 18px; color: #7f8c8d;")
        self.loading_widget.setAlignment(Qt.AlignCenter)
        self.stack.addWidget(self.loading_widget)
        
        defer_initial_load(self, self.check_session, 100)

    def _ensure_start_widget(self):
        if self.start_widget is not None:
            return self.start_widget, False

        from .session_startwidget import SessionStartWidget

        self.start_widget = SessionStartWidget(self.manager, self.current_user, self.on_start)
        self.stack.addWidget(self.start_widget)
        return self.start_widget, True

    def check_session(self):
        active_session = self.manager.sessions.get_active_session_by_user(self.current_user['id'])
        if active_session:
            self.on_start(
                active_session['id'], 
                active_session['location_id'], 
                active_session['location_name']
            )
        else:
            self.start_widget, created = self._ensure_start_widget()
            self.stack.setCurrentWidget(self.start_widget)
            if not created and hasattr(self.start_widget, 'refresh_data'):
                self.start_widget.refresh_data()

    def on_start(self, sess_id, loc_id, loc_name):
        if self.pos_widget is not None:
            self.stack.removeWidget(self.pos_widget)
            self.pos_widget.deleteLater()

        info = {
            'id': sess_id, 
            'location_id': loc_id, 
            'location_name': loc_name,
            'user_id': self.current_user['id']
        }

        from .POS.pos_interface_widget import POSInterfaceWidget

        self.pos_widget = POSInterfaceWidget(self.manager, info, self.on_close)
        self.stack.addWidget(self.pos_widget)
        self.stack.setCurrentWidget(self.pos_widget)

    def on_close(self, sess_id, counts_dict=None, notes=""):
        if counts_dict is None:
            counts_dict = {1: 0.0} 

        success = self.manager.sessions.close_session_multi_currency(
            sess_id, 
            self.current_user['id'], 
            counts_dict, 
            notes
        )
        
        if success:
            self.start_widget, created = self._ensure_start_widget()
            self.stack.setCurrentWidget(self.start_widget)
            if self.pos_widget is not None:
                self.stack.removeWidget(self.pos_widget)
                self.pos_widget.deleteLater()
                self.pos_widget = None
            if not created:
                self.start_widget.refresh_data()
        else:
            QMessageBox.warning(self, "Error", "Failed to close session (Database Error).")

    def refresh_data(self):
        if self.pos_widget is not None and self.stack.currentWidget() is self.pos_widget:
            self.pos_widget.inp_barcode.setFocus()
            QTimer.singleShot(0, self._refresh_product_search)
        else:
            self.check_session()

    def _refresh_product_search(self):
        if self.pos_widget is not None and self.stack.currentWidget() is self.pos_widget:
            self.pos_widget.load_inventory_cache()
