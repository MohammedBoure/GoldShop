# ui/widgets/sales/sales_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QStackedWidget, QMessageBox
)
from PySide6.QtCore import QTimer
from .POS.pos_interface_widget import POSInterfaceWidget
from .session_startwidget import SessionStartWidget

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
        
        self.start_widget = SessionStartWidget(self.manager, self.current_user, self.on_start)
        self.stack.addWidget(self.start_widget)
        
        QTimer.singleShot(100, self.check_session)

    def check_session(self):
        active_session = self.manager.sessions.get_active_session_by_user(self.current_user['id'])
        if active_session:
            self.on_start(
                active_session['id'], 
                active_session['location_id'], 
                active_session['location_name']
            )
        else:
            self.stack.setCurrentIndex(0)

    def on_start(self, sess_id, loc_id, loc_name):
        while self.stack.count() > 1:
            widget = self.stack.widget(1)
            self.stack.removeWidget(widget)
            widget.deleteLater()

        info = {
            'id': sess_id, 
            'location_id': loc_id, 
            'location_name': loc_name,
            'user_id': self.current_user['id']
        }

        pos_widget = POSInterfaceWidget(self.manager, info, self.on_close)
        self.stack.addWidget(pos_widget)
        self.stack.setCurrentIndex(1)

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
            self.stack.setCurrentIndex(0)
            if self.stack.count() > 1:
                widget = self.stack.widget(1)
                self.stack.removeWidget(widget)
                widget.deleteLater()
        else:
            QMessageBox.warning(self, "Error", "Failed to close session (Database Error).")

    def refresh_data(self):
        if self.stack.currentIndex() == 1:
            pos_widget = self.stack.widget(1)
            if hasattr(pos_widget, 'refresh_data'):
                pos_widget.refresh_data()