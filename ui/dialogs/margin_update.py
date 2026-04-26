# ui/widgets/inventory/margin_update_dialog.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QDoubleSpinBox,
    QComboBox, QPushButton, QMessageBox, QGroupBox, QFormLayout
)
from PySide6.QtCore import Qt
import qtawesome as qta

class MarginUpdateDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Mise à jour de la Marge par Poids")
        self.setFixedSize(450, 320)
        self.setStyleSheet("QDialog { background-color: #f4f7fa; }")
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)

        # العنوان
        header_label = QLabel("⚖️ Mettre à jour la marge selon le poids")
        header_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #2980b9; margin-bottom: 10px;")
        header_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(header_label)

        # صندوق الإعدادات
        group_box = QGroupBox("Paramètres de mise à jour")
        group_box.setStyleSheet("""
            QGroupBox { font-weight: bold; border: 2px solid #bdc3c7; border-radius: 8px; 
            margin-top: 10px; padding: 15px; background-color: white; }
        """)
        form_layout = QFormLayout(group_box)
        form_layout.setSpacing(15)

        input_style = "font-size: 15px; font-weight: bold; padding: 5px; border: 1px solid #bdc3c7; border-radius: 5px; background-color: #f9f9f9;"

        # 1. نطاق الوزن (من - إلى)
        weight_layout = QHBoxLayout()
        self.spin_min_weight = QDoubleSpinBox()
        self.spin_min_weight.setRange(0, 10000)
        self.spin_min_weight.setDecimals(2)
        self.spin_min_weight.setSuffix(" g")
        self.spin_min_weight.setStyleSheet(input_style)

        self.spin_max_weight = QDoubleSpinBox()
        self.spin_max_weight.setRange(0, 10000)
        self.spin_max_weight.setDecimals(2)
        self.spin_max_weight.setValue(5.0) # قيمة افتراضية
        self.spin_max_weight.setSuffix(" g")
        self.spin_max_weight.setStyleSheet(input_style)

        lbl_to = QLabel(" à ")
        lbl_to.setStyleSheet("font-weight: bold; font-size: 14px;")

        weight_layout.addWidget(self.spin_min_weight)
        weight_layout.addWidget(lbl_to)
        weight_layout.addWidget(self.spin_max_weight)

        form_layout.addRow("Nid de Poids (De - À) :", weight_layout)

        # 2. نوع الفائدة
        self.combo_margin_type = QComboBox()
        self.combo_margin_type.addItem("Pourcentage (%)", "PERCENTAGE")
        self.combo_margin_type.addItem("Fixe (DA/g)", "FIXED")
        self.combo_margin_type.setStyleSheet(input_style)
        self.combo_margin_type.currentIndexChanged.connect(self.update_suffix)
        form_layout.addRow("Type de Marge :", self.combo_margin_type)

        # 3. الفائدة الجديدة
        self.spin_new_margin = QDoubleSpinBox()
        self.spin_new_margin.setRange(0, 1000000)
        self.spin_new_margin.setDecimals(2)
        self.spin_new_margin.setSuffix(" %")
        self.spin_new_margin.setStyleSheet(input_style + "background-color: #e8f8f5; color: #27ae60;")
        form_layout.addRow("Nouvelle Marge :", self.spin_new_margin)

        layout.addWidget(group_box)

        # الأزرار
        btn_layout = QHBoxLayout()
        btn_cancel = QPushButton(" Annuler")
        btn_cancel.setIcon(qta.icon("fa5s.times", color="#c0392b"))
        btn_cancel.setStyleSheet("padding: 8px; font-weight: bold; font-size: 14px;")
        btn_cancel.clicked.connect(self.reject)

        btn_update = QPushButton(" Mettre à jour")
        btn_update.setIcon(qta.icon("fa5s.check-circle", color="white"))
        btn_update.setStyleSheet("background-color: #27ae60; color: white; padding: 8px; font-weight: bold; font-size: 14px; border-radius: 5px;")
        btn_update.clicked.connect(self.apply_update)

        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_update)
        layout.addLayout(btn_layout)

    def update_suffix(self):
        """تغيير الرمز % أو DA حسب نوع الفائدة المختار"""
        if self.combo_margin_type.currentData() == "PERCENTAGE":
            self.spin_new_margin.setSuffix(" %")
        else:
            self.spin_new_margin.setSuffix(" DA/g")

    def apply_update(self):
        min_w = self.spin_min_weight.value()
        max_w = self.spin_max_weight.value()
        m_type = self.combo_margin_type.currentData()
        n_margin = self.spin_new_margin.value()

        if min_w > max_w:
            QMessageBox.warning(self, "Erreur", "Le poids minimum ne peut pas être supérieur au poids maximum.")
            return

        suffix_str = "%" if m_type == "PERCENTAGE" else "DA/g"
        
        reply = QMessageBox.question(
            self, "Confirmation",
            f"Voulez-vous vraiment appliquer une marge de {n_margin} {suffix_str}\n"
            f"aux articles pesant entre {min_w}g et {max_w}g ?",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            affected = self.manager.inventory.update_margin_by_weight_range(min_w, max_w, m_type, n_margin)
            
            if affected > 0:
                QMessageBox.information(self, "Succès", f"Mise à jour réussie.\n{affected} article(s) modifié(s).")
                self.accept()
            elif affected == 0:
                QMessageBox.information(self, "Info", "Aucun article trouvé dans cette plage de poids avec ce type de marge.")
            else:
                QMessageBox.critical(self, "Erreur", "Une erreur s'est produite lors de la mise à jour.")