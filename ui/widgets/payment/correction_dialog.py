# ui/widgets/payment/correction_dialog.py

import math

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, 
    QLineEdit, QPushButton, QMessageBox, QLabel, QComboBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
import qtawesome as qta

class SaleCorrectionDialog(QDialog):
    def __init__(self, sale_id, manager, parent=None, current_user=None):
        super().__init__(parent)
        self.sale_id = sale_id
        self.manager = manager
        self.current_user = current_user or {}
        self.current_inventory_id = None
        self.sale_client_id = None
        self.sale_item_count = 0
        self.data_loaded = False
        self.setWindowTitle(f"⚠️ Correction Avancée - Opération N° {sale_id}")
        self.setFixedSize(500, 600)
        self.setStyleSheet("""
            QDialog { background-color: white; }
            QGroupBox { font-weight: bold; font-size: 14px; border: 1px solid #e74c3c; border-radius: 6px; margin-top: 10px; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #c0392b; }
            QLineEdit { padding: 5px; font-size: 14px; border: 1px solid #bdc3c7; border-radius: 4px; }
            QLineEdit:disabled { background-color: #ecf0f1; color: #7f8c8d; }
        """)
        self._init_ui()
        self.load_data()

    def _init_ui(self):
        root = QVBoxLayout(self)

        # ── مجموعة المبالغ المالية ──
        grp_money = QGroupBox("Mise à jour des Montants (DA)")
        form_money = QFormLayout(grp_money)
        self.inp_final_amount = QLineEdit()
        self.inp_paid_amount = QLineEdit()
        self.inp_paid_amount.textChanged.connect(self._calc_rest_money)
        self.inp_final_amount.textChanged.connect(self._calc_rest_money)
        self.lbl_rest_money = QLabel("0.00")
        self.lbl_rest_money.setStyleSheet("font-weight: bold; color: #c0392b; font-size: 15px;")
        
        form_money.addRow("Prix Total:", self.inp_final_amount)
        form_money.addRow("Total Versé:", self.inp_paid_amount)
        form_money.addRow("Reste:", self.lbl_rest_money)
        root.addWidget(grp_money)

        # ── مجموعة الأوزان ──
        grp_weight = QGroupBox("Mise à jour des Poids (g)")
        form_weight = QFormLayout(grp_weight)
        self.inp_total_weight = QLineEdit()
        self.inp_paid_weight = QLineEdit()
        self.inp_paid_weight.textChanged.connect(self._calc_rest_weight)
        self.inp_total_weight.textChanged.connect(self._calc_rest_weight)
        self.lbl_rest_weight = QLabel("0.00")
        self.lbl_rest_weight.setStyleSheet("font-weight: bold; color: #c0392b; font-size: 15px;")
        
        form_weight.addRow("Poids Total:", self.inp_total_weight)
        form_weight.addRow("Poids Payé:", self.inp_paid_weight)
        form_weight.addRow("Reste Poids:", self.lbl_rest_weight)
        root.addWidget(grp_weight)

        # ── مجموعة المنتوج ──
        grp_product = QGroupBox("Remplacement d'Article (Optionnel)")
        form_product = QFormLayout(grp_product)
        self.inp_new_barcode = QLineEdit()
        self.inp_new_barcode.setPlaceholderText("Code-barre du nouvel article...")
        self.inp_reason = QLineEdit()
        self.inp_reason.setPlaceholderText("Motif obligatoire de la correction...")
        self.lbl_current_product = QLabel("Chargement...")
        self.lbl_current_product.setStyleSheet("color: #2980b9; font-weight: bold;")
        
        form_product.addRow("Article Actuel:", self.lbl_current_product)
        form_product.addRow("Nouveau Code:", self.inp_new_barcode)
        form_product.addRow("Motif:", self.inp_reason)
        root.addWidget(grp_product)

        # ── الأزرار ──
        btn_lay = QHBoxLayout()
        btn_cancel = QPushButton("Annuler")
        btn_cancel.clicked.connect(self.reject)
        
        btn_save = QPushButton(" 💾 Appliquer la Correction")
        btn_save.setFixedHeight(35) # 🟢 تم تحديد الارتفاع برمجياً بشكل صحيح
        btn_save.setStyleSheet("background-color: #e74c3c; color: white; font-weight: bold; border-radius: 4px;")
        btn_save.clicked.connect(self.save_correction)
        
        btn_lay.addWidget(btn_cancel)
        btn_lay.addWidget(btn_save)
        root.addLayout(btn_lay)

    def load_data(self):
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                # جلب بيانات المبيعات
                cursor.execute("SELECT * FROM Sales WHERE id = %s", (self.sale_id,))
                sale = cursor.fetchone()
                if sale:
                    self.sale_client_id = sale.get('client_id')
                    self.inp_final_amount.setText(str(sale['final_amount'] or 0))
                    self.inp_paid_amount.setText(str(sale['paid_amount'] or 0))
                    self.inp_total_weight.setText(str(sale['total_weight'] or 0))
                    self.inp_paid_weight.setText(str(sale['paid_weight'] or 0))
                else:
                    QMessageBox.warning(self, "Erreur", "Facture introuvable.")
                    self.reject()
                    return
                
                # جلب المنتوج الحالي
                cursor.execute("""
                    SELECT i.id, i.name, i.barcode,
                           (SELECT COUNT(*) FROM SaleItems WHERE sale_id = %s) AS item_count
                    FROM SaleItems si JOIN Inventory i ON si.inventory_id = i.id 
                    WHERE si.sale_id = %s LIMIT 1
                """, (self.sale_id, self.sale_id))
                item = cursor.fetchone()
                if item:
                    self.current_inventory_id = item['id']
                    self.sale_item_count = int(item.get('item_count') or 1)
                    self.lbl_current_product.setText(f"[{item['barcode']}] {item['name']}")
                else:
                    self.lbl_current_product.setText("Aucun article lié.")
                self.data_loaded = True
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Impossible de charger les données: {e}")
            self.reject()

    def _calc_rest_money(self):
        try:
            tot = float(self.inp_final_amount.text() or 0)
            paid = float(self.inp_paid_amount.text() or 0)
            self.lbl_rest_money.setText(f"{max(0, tot - paid):.2f}")
        except: pass

    def _calc_rest_weight(self):
        try:
            tot = float(self.inp_total_weight.text() or 0)
            paid = float(self.inp_paid_weight.text() or 0)
            self.lbl_rest_weight.setText(f"{max(0, tot - paid):.2f}")
        except: pass

    def save_correction(self):
        if not self.data_loaded:
            QMessageBox.warning(self, "Erreur", "La facture n'a pas été chargée correctement.")
            return

        try:
            tot_money = float(self.inp_final_amount.text() or 0)
            paid_money = float(self.inp_paid_amount.text() or 0)
            
            tot_weight = float(self.inp_total_weight.text() or 0)
            paid_weight = float(self.inp_paid_weight.text() or 0)

            if not all(math.isfinite(value) for value in (tot_money, paid_money, tot_weight, paid_weight)):
                QMessageBox.warning(self, "Erreur", "Les montants et les poids doivent être des nombres finis.")
                return

            if min(tot_money, paid_money, tot_weight, paid_weight) < 0:
                QMessageBox.warning(self, "Erreur", "Les montants et les poids ne peuvent pas être négatifs.")
                return

            if paid_money > tot_money + 0.05:
                QMessageBox.warning(self, "Erreur", "Le total versé ne peut pas dépasser le prix total.")
                return

            if paid_weight > tot_weight + 0.005:
                QMessageBox.warning(self, "Erreur", "Le poids payé ne peut pas dépasser le poids total.")
                return

            reason = self.inp_reason.text().strip()
            if not reason:
                QMessageBox.warning(self, "Erreur", "Le motif de la correction est obligatoire.")
                return

            rest_money = max(0, round(tot_money - paid_money, 2))
            rest_weight = max(0, round(tot_weight - paid_weight, 3))
            
            if rest_money <= 0.05 and rest_weight <= 0.005:
                status = 'Paid'
            elif paid_money > 0.01 or paid_weight > 0.005:
                status = 'Partial'
            else:
                status = 'Unpaid'

            data = {
                'final_amount': tot_money, 'paid_amount': paid_money, 'remaining_amount': rest_money,
                'total_weight': tot_weight, 'paid_weight': paid_weight, 'remaining_weight': rest_weight,
                'payment_status': status,
                'new_inventory_id': None,
                'correction_reason': reason,
                'user_id': int(self.current_user.get('id') or 1),
            }

            # التحقق من وجود كود جديد (استبدال المنتوج)
            barcode = self.inp_new_barcode.text().strip()
            if barcode:
                if self.sale_item_count != 1:
                    QMessageBox.warning(
                        self,
                        "Erreur",
                        "Le remplacement d'article est autorisé uniquement pour une facture contenant un seul article."
                    )
                    return
                with self.manager.db.get_db_connection() as conn:
                    cursor = conn.cursor(dictionary=True)
                    cursor.execute("SELECT id, status, reserved_for_client_id FROM Inventory WHERE barcode = %s", (barcode,))
                    inv = cursor.fetchone()
                    if inv:
                        if inv['id'] != self.current_inventory_id and inv.get('status') not in ('Available', 'Reserved'):
                            QMessageBox.warning(
                                self,
                                "Erreur",
                                "Le nouvel article doit être disponible ou réservé, pas vendu/partiellement vendu."
                            )
                            return
                        if (
                            inv['id'] != self.current_inventory_id
                            and inv.get('status') == 'Reserved'
                            and inv.get('reserved_for_client_id') not in (None, self.sale_client_id)
                        ):
                            QMessageBox.warning(
                                self,
                                "Erreur",
                                "Cet article est réservé pour un autre client."
                            )
                            return
                        data['new_inventory_id'] = inv['id']
                    else:
                        QMessageBox.warning(self, "Erreur", "Le nouveau code-barre n'existe pas dans l'inventaire.")
                        return

            reply = QMessageBox.question(
                self,
                "Confirmation",
                "Voulez-vous vraiment forcer cette correction ? Cette action modifiera la base de données de manière irréversible.",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply == QMessageBox.No:
                return

            if self.manager.sales.force_correct_sale_and_item(self.sale_id, data):
                QMessageBox.information(self, "Succès", "Correction appliquée avec succès.")
                self.accept()
            else:
                QMessageBox.warning(self, "Erreur", "Une erreur est survenue lors de la correction.")

        except ValueError:
            QMessageBox.warning(self, "Erreur", "Veuillez entrer des valeurs numériques valides.")
