# ui/tools/audit_tool.py

from PySide6.QtWidgets import (QDialog, QVBoxLayout, QComboBox, QDoubleSpinBox, 
                               QLabel, QLineEdit, QPushButton, QFormLayout, 
                               QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractSpinBox)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

class GlobalAuditDialog(QDialog):
    def __init__(self, data_manager, current_user, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Audit de Caisse (Multi-Devises)")
        self.resize(650, 550) # زيادة حجم النافذة قليلاً
        self.data_manager = data_manager
        self.current_user = current_user
        self.selected_session_id = None
        self.currencies_map = {} 
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Header
        lbl_icon = QLabel()
        lbl_icon.setPixmap(qta.icon("fa5s.coins", color="#f39c12").pixmap(60, 60))
        lbl_icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl_icon)
        
        lbl_info = QLabel("Sélectionnez une caisse et saisissez les montants trouvés")
        lbl_info.setAlignment(Qt.AlignCenter)
        lbl_info.setStyleSheet("color: #7f8c8d; font-weight: bold; font-size: 14px; margin-bottom: 10px;")
        layout.addWidget(lbl_info)

        # اختيار الصندوق
        form_top = QFormLayout()
        self.combo_location = QComboBox()
        self.combo_location.setFixedHeight(35)
        self.combo_location.currentIndexChanged.connect(self.check_register_status)
        
        self.lbl_status = QLabel("---")
        self.lbl_status.setStyleSheet("font-size: 13px;")
        
        form_top.addRow("Caisse:", self.combo_location)
        form_top.addRow("État:", self.lbl_status)
        layout.addLayout(form_top)

        # --- جدول العملات (التعديلات هنا) ---
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Devise", "Système (Théorique)", "Réel (Trouvé)", "Écart"])
        
        # 1. ضبط عرض الأعمدة
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents) # العملة تأخذ حجم النص
        header.setSectionResizeMode(1, QHeaderView.Stretch)          # المتوقع يتمدد
        header.setSectionResizeMode(2, QHeaderView.Stretch)          # المدخل يتمدد
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents) # الفرق يأخذ حجم النص
        
        # 2. زيادة ارتفاع الصفوف (الحل لمشكلة التداخل)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(55) # ارتفاع 55 بكسل لكل صف
        
        # 3. ستايل الجدول
        self.table.setShowGrid(False)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: white;
                border: 1px solid #dcdcdc;
                border-radius: 8px;
                selection-background-color: transparent;
            }
            QTableWidget::item {
                border-bottom: 1px solid #f0f0f0;
                padding-left: 10px;
            }
            QHeaderView::section {
                background-color: #f8f9fa;
                padding: 8px;
                border: none;
                border-bottom: 2px solid #ddd;
                font-weight: bold;
                color: #2c3e50;
            }
        """)

        layout.addWidget(self.table)

        # ملاحظات
        self.txt_notes = QLineEdit()
        self.txt_notes.setPlaceholderText("Remarque (ex: Vérification devise)")
        self.txt_notes.setFixedHeight(40)
        layout.addWidget(self.txt_notes)
        
        # زر الحفظ
        self.btn_save = QPushButton("Enregistrer l'Audit")
        self.btn_save.setIcon(qta.icon("fa5s.save", color="white"))
        self.btn_save.setFixedHeight(45)
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #27ae60; 
                color: white; 
                font-weight: bold; 
                font-size: 14px;
                border-radius: 8px;
            }
            QPushButton:hover { background-color: #2ecc71; }
            QPushButton:disabled { background-color: #bdc3c7; }
        """)
        self.btn_save.clicked.connect(self.save_audit)
        self.btn_save.setEnabled(False) 
        layout.addWidget(self.btn_save)
        
        self.load_locations()

    def load_locations(self):
        self.combo_location.clear()
        self.combo_location.addItem("- Choisir -", None)
        try:
            regs = self.data_manager.treasury.get_registers()
            for r in regs:
                self.combo_location.addItem(f"🖥️ {r['name']}", r['id'])
        except: pass

    def check_register_status(self):
        loc_id = self.combo_location.currentData()
        self.table.setRowCount(0)
        
        if not loc_id:
            self.lbl_status.setText("---")
            self.btn_save.setEnabled(False)
            return

        session = self.data_manager.sessions.get_last_session_any_status(loc_id)
        
        if session:
            self.selected_session_id = session['id']
            
            user_info = self.data_manager.users.get_user_by_id(session['user_id'])
            user_name = user_info['username'] if user_info else "?"
            
            if session['status'] == 'OPEN':
                self.lbl_status.setText(f"🟢 SESSION OUVERTE ({user_name})")
                self.lbl_status.setStyleSheet("color: green; font-weight: bold;")
            else:
                self.lbl_status.setText(f"🟠 SESSION FERMÉE (Dernière: {user_name})")
                self.lbl_status.setStyleSheet("color: #e67e22; font-weight: bold;")
            
            self.populate_currency_table(session['id'])
            self.btn_save.setEnabled(True)
        else:
            self.selected_session_id = None
            self.lbl_status.setText("⚪ Jamais utilisée")
            self.lbl_status.setStyleSheet("color: gray;")
            self.btn_save.setEnabled(False) 

    def populate_currency_table(self, session_id):
        try:
            currencies = self.data_manager.currencies.get_all_currencies()
            expected_data = self.data_manager.sessions.get_session_expected_totals_all_currencies(session_id)
            
            self.table.setRowCount(len(currencies))
            self.currencies_map = {}
            
            for row, curr in enumerate(currencies):
                curr_id = curr['id']
                self.currencies_map[row] = curr_id
                
                # 1. اسم العملة
                item_name = QTableWidgetItem(f"{curr['code']} ({curr['symbol']})")
                item_name.setFont(QFont("Segoe UI", 10, QFont.Bold))
                self.table.setItem(row, 0, item_name)
                
                # 2. المتوقع
                exp_val = expected_data.get(curr_id, 0.0)
                item_exp = QTableWidgetItem(f"{exp_val:,.2f}")
                item_exp.setFlags(Qt.ItemIsEnabled) 
                item_exp.setBackground(QColor("#f8f9fa"))
                item_exp.setFont(QFont("Segoe UI", 10))
                self.table.setItem(row, 1, item_exp)
                
                # 3. المدخل (SpinBox محسن)
                spin = QDoubleSpinBox()
                spin.setRange(-100000000, 100000000)
                spin.setDecimals(2)
                spin.setValue(exp_val)
                # إخفاء الأزرار الصغيرة لتوفير المساحة
                spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
                spin.setAlignment(Qt.AlignCenter)
                spin.setStyleSheet("""
                    QDoubleSpinBox {
                        font-size: 16px; 
                        font-weight: bold; 
                        color: #2980b9; 
                        padding: 5px;
                        border: 1px solid #bdc3c7;
                        border-radius: 6px;
                        background-color: #f0f7fb;
                    }
                    QDoubleSpinBox:focus {
                        border: 2px solid #3498db;
                        background-color: #ffffff;
                    }
                """)
                spin.valueChanged.connect(lambda val, r=row, e=exp_val: self.update_diff(r, val, e))
                self.table.setCellWidget(row, 2, spin)
                
                # 4. الفرق
                self.update_diff(row, exp_val, exp_val)
                
        except Exception as e:
            print(f"Error populate: {e}")

    def update_diff(self, row, current_val, expected_val):
        diff = current_val - expected_val
        item_diff = QTableWidgetItem(f"{diff:+,.2f}")
        item_diff.setTextAlignment(Qt.AlignCenter)
        item_diff.setFlags(Qt.ItemIsEnabled)
        item_diff.setFont(QFont("Segoe UI", 10, QFont.Bold))
        
        if diff < -0.01:
            item_diff.setForeground(QColor("#c0392b")) # أحمر
            item_diff.setText(f"{diff:,.2f} (Manque)")
        elif diff > 0.01:
            item_diff.setForeground(QColor("#27ae60")) # أخضر
            item_diff.setText(f"+{diff:,.2f} (Excédent)")
        else:
            item_diff.setForeground(QColor("#2c3e50")) # أسود
            item_diff.setText("Correct")
            
        self.table.setItem(row, 3, item_diff)

    def save_audit(self):
        if not self.selected_session_id: return
        
        counts = {}
        for row in range(self.table.rowCount()):
            curr_id = self.currencies_map.get(row)
            spin = self.table.cellWidget(row, 2)
            if curr_id and spin:
                counts[curr_id] = spin.value()
        
        notes = self.txt_notes.text()
        auditor_id = self.current_user['id']
        
        if "FERMÉE" in self.lbl_status.text():
            notes = f"[HORS SESSION] {notes}"

        confirm = QMessageBox.question(self, "Confirmer l'Audit", 
                                       "Enregistrer ce comptage pour toutes les devises ?",
                                       QMessageBox.Yes | QMessageBox.No)
        
        if confirm == QMessageBox.Yes:
            success = self.data_manager.sessions.perform_multi_currency_audit(
                self.selected_session_id, auditor_id, counts, notes
            )
            if success:
                QMessageBox.information(self, "Succès", "Audit enregistré avec succès.")
                self.accept()
            else:
                QMessageBox.warning(self, "Erreur", "Erreur lors de l'enregistrement.")