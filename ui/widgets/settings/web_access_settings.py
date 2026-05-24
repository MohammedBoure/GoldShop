from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMessageBox,
)

from web_security import clear_web_password, set_web_password, web_password_configured


class WebAccessSettingsGroup(QGroupBox):
    def __init__(self, config, parent=None):
        super().__init__("Acces Web securise", parent)
        self._configured = web_password_configured(config)
        layout = QFormLayout(self)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self._refresh_status()

        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("Minimum 8 caracteres; vide = conserver")

        self.confirm_password = QLineEdit()
        self.confirm_password.setEchoMode(QLineEdit.Password)
        self.confirm_password.setPlaceholderText("Confirmer le nouveau mot de passe")

        self.clear_password = QCheckBox("Supprimer le mot de passe et bloquer l'acces Web")
        self.clear_password.toggled.connect(self._toggle_inputs)

        note = QLabel(
            "Le site et les API restent bloques tant qu'aucun mot de passe Web n'est configure."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #7f8c8d; font-size: 11px;")

        layout.addRow("Etat:", self.status)
        layout.addRow("Nouveau mot de passe:", self.password)
        layout.addRow("Confirmation:", self.confirm_password)
        layout.addRow(self.clear_password)
        layout.addRow(note)

    def _refresh_status(self):
        if self._configured:
            self.status.setText("Configure - une connexion est requise pour le site et les API.")
            self.status.setStyleSheet("color: #1e8449; font-weight: bold;")
        else:
            self.status.setText("Non configure - acces Web bloque.")
            self.status.setStyleSheet("color: #c0392b; font-weight: bold;")

    def _toggle_inputs(self, clear_requested):
        self.password.setEnabled(not clear_requested)
        self.confirm_password.setEnabled(not clear_requested)

    def update_config(self, config):
        if self.clear_password.isChecked():
            clear_web_password(config)
            self._configured = False
            self.password.clear()
            self.confirm_password.clear()
            self._refresh_status()
            return True

        password = self.password.text()
        confirmation = self.confirm_password.text()
        if not password and not confirmation:
            return True
        if password != confirmation:
            QMessageBox.warning(self, "Acces Web", "Les mots de passe Web ne correspondent pas.")
            return False
        try:
            set_web_password(config, password)
        except ValueError as error:
            QMessageBox.warning(self, "Acces Web", str(error))
            return False

        self._configured = True
        self.password.clear()
        self.confirm_password.clear()
        self._refresh_status()
        return True
