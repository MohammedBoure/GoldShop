from PySide6.QtWidgets import QMessageBox


class POSSessionManager:
    """
    Mixin — إدارة الجلسة: تدقيق الصندوق، إغلاق الجلسة،
    تحديث البيانات، فتح مبيعات اليوم.
    يعتمد على: self.manager, self.session_info,
               self.on_close_session, self.inp_barcode
    """

    def verify_session_active(self):
        if not self.manager.sessions.is_register_open(self.session_info['location_id']):
            QMessageBox.critical(
                self, "Erreur Session",
                "Cette session est fermée ! Impossible de vendre."
            )
            self.request_close()
            return False
        return True

    def perform_audit(self):
        from ui.dialogs.audit_dialog import AuditDialog
        try:
            dlg = AuditDialog(self.manager, self.session_info['id'], self)
            dlg.exec()
        except Exception as e:
            QMessageBox.warning(self, "Erreur", str(e))

    def open_daily_sales(self):
        from ..sales import DailySalesDialog
        dlg = DailySalesDialog(self.manager, self)
        dlg.exec()
        self.load_inventory_cache()

    def request_close(self):
        from ui.dialogs.close_session import CloseSessionDialog
        try:
            current_role = "Sales"
            user_data = self.manager.users.get_user_by_id(self.session_info['user_id'])
            if user_data:
                current_role = user_data['role']

            dlg = CloseSessionDialog(
                self.manager, self.session_info['id'], current_role, self
            )
            if dlg.exec():
                counts_dict, notes = dlg.get_data()
                self.on_close_session(self.session_info['id'], counts_dict, notes)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Closure Error: {e}")

    def load_data(self):
        self.load_clients(keep_client_id=self.current_client_id)
        self.load_inventory_cache()
        self.inp_barcode.setFocus()

    def refresh_data(self):
        self.load_data()
        self.inp_barcode.setPlaceholderText("Données mises à jour...")
        from PySide6.QtCore import QTimer
        QTimer.singleShot(
            2000,
            lambda: self.inp_barcode.setPlaceholderText("Scanner ou taper le nom...")
        )

    def force_french_keyboard(self):
        import platform
        if platform.system() == "Windows":
            try:
                import ctypes
                user32 = ctypes.WinDLL('user32', use_last_error=True)
                hkl    = user32.LoadKeyboardLayoutW("0000040C", 1 | 0x00000100)
                hwnd   = int(self.window().winId())
                if hwnd:
                    user32.PostMessageW(hwnd, 0x0050, 0, hkl)
            except Exception as e:
                print(f"Erreur changement clavier: {e}")
