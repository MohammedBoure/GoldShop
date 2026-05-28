# ui/widgets/services/repairs_view.py
import json
import os
import datetime
import math
import requests  
import sys 

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLineEdit, QFormLayout, QGroupBox, 
    QMessageBox, QComboBox, QDoubleSpinBox, QLabel, QDateEdit, QDialog,
    QDialogButtonBox, QCheckBox, QFrame
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor
import qtawesome as qta

from database.system_logger import active_user_id
from ui.deferred_loading import defer_initial_load
from ui.touch_design import (
    apply_touch_button_defaults,
    apply_touch_input_defaults,
    apply_touch_table_defaults,
)
from ui.tools.virtual_keyboard import VirtualKeyboardDialog
from .repairs_dialog import ReceiveFromArtisanDialog, EditRepairDialog, RepairDetailsDialog, SelectArtisanDialog, DeliverToClientDialog
from .repair_touch_helpers import (
    build_artisan_receipt_summary,
    build_delivery_summary,
    build_repair_creation_summary,
    build_status_transition_summary,
    confirm_repair_summary,
    repair_status_label,
    wrap_repair_numpad,
)

# ============================================================
# RepairsView Class
# ============================================================
class RepairsView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        
        self.current_page = 1
        self.page_size = 50 
        self.total_pages = 1
        self.vkb = None
        
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        table_layout = QVBoxLayout()
        
        # ==========================================
        # تقسيم الشريط العلوي إلى صفين
        # ==========================================
        toolbar_container = QVBoxLayout()
        toolbar_container.setSpacing(10) 
        
        # --- الصف الأول (Ligne 1): الفلاتر والبحث ---
        row1 = QHBoxLayout()
        
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate.currentDate().addMonths(-3))
        self.date_from.dateChanged.connect(self.refresh_data)
        apply_touch_input_defaults(self.date_from)

        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())
        self.date_to.dateChanged.connect(self.refresh_data)
        apply_touch_input_defaults(self.date_to)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Recherche: client, telephone, numero, artisan...")
        self.search_input.textChanged.connect(self.filter_table)
        apply_touch_input_defaults(self.search_input)
        
        self.chk_history = QCheckBox("Historique Complet")
        self.chk_history.setToolTip("Cocher pour afficher aussi les réparations livrées et annulées")
        self.chk_history.stateChanged.connect(self.refresh_data)
        
        self.btn_refresh = QPushButton()
        self.btn_refresh.setIcon(qta.icon("fa5s.sync-alt", color="#2c3e50"))
        self.btn_refresh.clicked.connect(self.refresh_data)
        apply_touch_button_defaults(self.btn_refresh)

        self.btn_keyboard = QPushButton("Clavier")
        self.btn_keyboard.clicked.connect(self.show_virtual_keyboard)
        apply_touch_button_defaults(self.btn_keyboard)

        row1.addWidget(QLabel("Du:"))
        row1.addWidget(self.date_from)
        row1.addWidget(QLabel("Au:"))
        row1.addWidget(self.date_to)
        
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setFrameShadow(QFrame.Sunken)
        row1.addWidget(line)
        
        row1.addWidget(self.search_input)
        row1.addWidget(self.btn_keyboard)
        row1.addWidget(self.chk_history)
        row1.addStretch() 
        row1.addWidget(self.btn_refresh)
        
        # --- الصف الثاني (Ligne 2): أزرار الإجراءات ---
        row2 = QHBoxLayout()
        
        self.btn_send = QPushButton("Envoyer Artisan")
        self.btn_send.setIcon(qta.icon("fa5s.shipping-fast", color="#2980b9"))
        self.btn_send.clicked.connect(self.action_send_to_artisan)
        apply_touch_button_defaults(self.btn_send)
        
        self.btn_receive = QPushButton("Recevoir Artisan")
        self.btn_receive.setIcon(qta.icon("fa5s.box-open", color="#27ae60"))
        self.btn_receive.clicked.connect(self.action_receive_from_artisan)
        apply_touch_button_defaults(self.btn_receive)
        
        self.btn_deliver = QPushButton("Livrer Client")
        self.btn_deliver.setIcon(qta.icon("fa5s.check-double", color="#8e44ad"))
        self.btn_deliver.clicked.connect(self.action_deliver_to_client)
        apply_touch_button_defaults(self.btn_deliver)

        self.btn_edit = QPushButton("Modifier")
        self.btn_edit.setIcon(qta.icon("fa5s.edit", color="#f39c12"))
        self.btn_edit.clicked.connect(self.action_edit_repair)
        apply_touch_button_defaults(self.btn_edit)

        self.btn_details = QPushButton("Détails")
        self.btn_details.setIcon(qta.icon("fa5s.info-circle", color="#34495e"))
        self.btn_details.clicked.connect(self.action_show_details)
        apply_touch_button_defaults(self.btn_details)

        # 🟢 إضافة زر الطباعة الجديد
        self.btn_print = QPushButton("Imprimer Ticket")
        self.btn_print.setIcon(qta.icon("fa5s.print", color="#2c3e50"))
        self.btn_print.clicked.connect(self.action_print_ticket)
        apply_touch_button_defaults(self.btn_print)

        row2.addWidget(self.btn_send)
        row2.addWidget(self.btn_receive)
        row2.addWidget(self.btn_deliver)
        row2.addWidget(self.btn_edit)
        row2.addWidget(self.btn_details)
        row2.addWidget(self.btn_print) # 🟢 تمت الإضافة
        row2.addStretch() 
        
        toolbar_container.addLayout(row1)
        toolbar_container.addLayout(row2)
        table_layout.addLayout(toolbar_container)

        # ==========================================
        # إعداد الجدول
        # ==========================================
        self.table = QTableWidget()
        cols = ["ID", "Client", "Telephone", "Article", "Type", "Recu le", "Poids In", "Statut", "Lieu", "Artisan"]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.clicked.connect(self.on_table_click)
        apply_touch_table_defaults(self.table)
        
        table_layout.addWidget(self.table)
        
        # ==========================================
        # واجهة التحكم في الصفحات (Pagination)
        # ==========================================
        pagination_layout = QHBoxLayout()
        
        self.btn_prev_page = QPushButton("Precedent")
        self.btn_prev_page.clicked.connect(self.prev_page)
        apply_touch_button_defaults(self.btn_prev_page)
        
        self.lbl_page_info = QLabel("Page 1 / 1")
        self.lbl_page_info.setStyleSheet("font-weight: bold; color: #2c3e50;")
        self.lbl_page_info.setAlignment(Qt.AlignCenter)
        
        self.btn_next_page = QPushButton("Suivant")
        self.btn_next_page.clicked.connect(self.next_page)
        apply_touch_button_defaults(self.btn_next_page)
        
        pagination_layout.addStretch()
        pagination_layout.addWidget(self.btn_prev_page)
        pagination_layout.addWidget(self.lbl_page_info)
        pagination_layout.addWidget(self.btn_next_page)
        pagination_layout.addStretch()
        
        table_layout.addLayout(pagination_layout)
        
        # ==========================================
        # إعداد نموذج الإضافة (الجانب الأيمن)
        # ==========================================
        form_wrapper = QGroupBox("Nouvelle Réparation")
        form_wrapper.setFixedWidth(420) 
        form_layout = QVBoxLayout(form_wrapper)
        
        form = QFormLayout()
        self.inp_client_name = QLineEdit()
        self.inp_client_name.setPlaceholderText("Nom du client")
        self.inp_client_phone = QLineEdit()
        self.inp_client_phone.setPlaceholderText("Telephone")
        self.inp_item_desc = QLineEdit()
        self.inp_item_desc.setPlaceholderText("Description de l'article")
        
        self.combo_task_type = QComboBox()
        self.combo_task_type.addItems(['Reparation', 'Nettoyage', 'Soudage', 'Other'])
        self.combo_task_type.setStyleSheet("padding: 4px;")
        
        self.inp_task_desc = QLineEdit()
        self.inp_task_desc.setPlaceholderText("Détails de l'intervention...")
        
        self.spin_weight_in = QDoubleSpinBox()
        self.spin_weight_in.setRange(0, 10000); self.spin_weight_in.setDecimals(2); self.spin_weight_in.setSuffix(" g")
        
        self.spin_client_price = QDoubleSpinBox()
        self.spin_client_price.setRange(0, 1000000); self.spin_client_price.setSuffix(" DA")
        
        self.date_delivery = QDateEdit()
        self.date_delivery.setDate(QDate.currentDate().addDays(3))
        self.date_delivery.setCalendarPopup(True)

        self.combo_initial_artisan = QComboBox()
        self.combo_initial_artisan.addItem("Aucun artisan maintenant", None)
        self.populate_artisan_combo()

        for widget in (
            self.inp_client_name,
            self.inp_client_phone,
            self.inp_item_desc,
            self.combo_task_type,
            self.inp_task_desc,
            self.spin_weight_in,
            self.spin_client_price,
            self.date_delivery,
            self.combo_initial_artisan,
        ):
            apply_touch_input_defaults(widget)

        form.addRow("Client:", self.inp_client_name)
        form.addRow("Téléphone:", self.inp_client_phone)
        form.addRow("Article:", self.inp_item_desc)
        form.addRow("Type Tâche:", self.combo_task_type)   
        form.addRow("Détails Tâche:", self.inp_task_desc) 
        form.addRow("Poids Reçu:", wrap_repair_numpad(self, self.spin_weight_in, "Poids recu"))
        form.addRow("Prix Client:", wrap_repair_numpad(self, self.spin_client_price, "Prix client"))
        form.addRow("Date Prévue:", self.date_delivery)
        form.addRow("Artisan:", self.combo_initial_artisan)
        
        form_layout.addLayout(form)

        self.lbl_form_error = QLabel("")
        self.lbl_form_error.setWordWrap(True)
        self.lbl_form_error.setVisible(False)
        self.lbl_form_error.setStyleSheet(
            "color: #c0392b; background: #fdecea; border: 1px solid #f5c6cb; "
            "border-radius: 6px; padding: 8px; font-weight: bold;"
        )
        form_layout.addWidget(self.lbl_form_error)
        
        self.btn_add = QPushButton("Créer Réparation")
        self.btn_add.setIcon(qta.icon("fa5s.plus-circle", color="white"))
        self.btn_add.setProperty("class", "btn_primary")
        self.btn_add.clicked.connect(self.add_repair)
        apply_touch_button_defaults(self.btn_add, primary=True)
        
        self.btn_clear = QPushButton("Annuler")
        self.btn_clear.clicked.connect(self.clear_form)
        apply_touch_button_defaults(self.btn_clear)
        
        form_layout.addSpacing(20)
        form_layout.addWidget(self.btn_add)
        form_layout.addWidget(self.btn_clear)
        form_layout.addStretch()

        layout.addLayout(table_layout, stretch=1)
        layout.addWidget(form_wrapper)

        self.inp_client_name.setFocus()
        defer_initial_load(self, self.refresh_data)

    def show_virtual_keyboard(self):
        if not self.vkb:
            self.vkb = VirtualKeyboardDialog(self)
        self.vkb.show()
        self.vkb.raise_()

    def populate_artisan_combo(self):
        combo = getattr(self, "combo_initial_artisan", None)
        suppliers_manager = getattr(self.manager, "suppliers", None)
        if combo is None or suppliers_manager is None:
            return
        try:
            artisans = [
                supplier for supplier in suppliers_manager.get_all_suppliers()
                if supplier.get("supplier_type") in ["ARTISAN", "BOTH"]
            ]
        except Exception:
            artisans = []
        for artisan in artisans:
            combo.addItem(artisan.get("name", "Artisan"), artisan.get("id"))

    def show_form_error(self, message):
        label = getattr(self, "lbl_form_error", None)
        if label is not None:
            label.setText(message)
            label.setVisible(bool(message))

    # ==========================================
    # دوال التحكم في الصفحات (Pagination)
    # ==========================================
    def refresh_data(self):
        self.current_page = 1
        self.load_data()

    def prev_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            self.load_data()

    def next_page(self):
        if self.current_page < self.total_pages:
            self.current_page += 1
            self.load_data()

    def load_data(self):
        self.table.setRowCount(0)
        filter_status = 'Active' 
        if self.chk_history.isChecked(): filter_status = None

        d_start = self.date_from.date().toPython()
        d_end = self.date_to.date().toPython()

        total_records = self.manager.repairs.get_repairs_count(
            status_filter=filter_status, 
            start_date=d_start, 
            end_date=d_end
        )
        
        self.total_pages = math.ceil(total_records / self.page_size) if total_records > 0 else 1
        
        if self.current_page > self.total_pages:
            self.current_page = self.total_pages

        offset = (self.current_page - 1) * self.page_size
        repairs = self.manager.repairs.get_all_repairs(
            status_filter=filter_status, 
            start_date=d_start, 
            end_date=d_end,
            limit=self.page_size,
            offset=offset
        )
        
        for row, rep in enumerate(repairs):
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(str(rep['id'])))
            self.table.setItem(row, 1, QTableWidgetItem(rep['client_name']))
            self.table.setItem(row, 2, QTableWidgetItem(rep.get('client_phone') or "-"))
            self.table.setItem(row, 3, QTableWidgetItem(rep['item_description']))
            
            task_type = rep.get('task_type', 'Reparation')
            type_item = QTableWidgetItem(task_type)
            type_item.setForeground(QColor("#8e44ad") if task_type != 'Reparation' else QColor("#2980b9"))
            self.table.setItem(row, 4, type_item)
            
            date_recv = rep['received_date']
            if isinstance(date_recv, datetime.datetime): date_recv = date_recv.strftime("%Y-%m-%d")
            self.table.setItem(row, 5, QTableWidgetItem(str(date_recv)))
            self.table.setItem(row, 6, QTableWidgetItem(f"{rep['weight_in']:.2f}"))
            
            status = rep['status']
            item_status = QTableWidgetItem(repair_status_label(status))
            item_status.setData(Qt.UserRole, status)
            if status == 'Received': item_status.setForeground(QColor("#e67e22"))
            elif status == 'SentToArtisan': item_status.setForeground(QColor("#3498db"))
            elif status == 'Ready': item_status.setForeground(QColor("#27ae60"))
            elif status == 'Delivered': item_status.setForeground(QColor("#7f8c8d"))
            
            self.table.setItem(row, 7, item_status)
            self.table.setItem(row, 8, QTableWidgetItem(rep.get('current_location', '')))
            self.table.setItem(row, 9, QTableWidgetItem(rep.get('artisan_name', '-')))
            
            self.table.item(row, 0).setData(Qt.UserRole, rep)
            
        self.lbl_page_info.setText(f"Page {self.current_page} / {self.total_pages}   (Total : {total_records})")
        self.btn_prev_page.setEnabled(self.current_page > 1)
        self.btn_next_page.setEnabled(self.current_page < self.total_pages)

        self.update_buttons_state()
        self.filter_table() 

    def selected_repair_data(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        try:
            item = self.table.item(row, 0)
            return item.data(Qt.UserRole) if item is not None else None
        except Exception:
            return None

    # 🟢 دالة طباعة تذكرة 80mm مباشرة عبر win32print (بدون سيرفر)
    def action_print_ticket(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)

        # 1. جلب إعدادات الطابعة والمحل
        printer_name = ""
        shop_name = "Bijouterie GoldShop"
        shop_address = ""
        shop_phone = ""
        try:
            if os.path.exists("config.json"):
                with open("config.json", "r", encoding="utf-8") as f:
                    config_data = json.load(f)
                    thermal_cfg = config_data.get("thermal_config", {})
                    printer_name = thermal_cfg.get("printer_name", config_data.get("printer_name", ""))
                    shop_name = thermal_cfg.get("store_name", config_data.get("shop_name", "Bijouterie GoldShop"))
                    shop_address = thermal_cfg.get("location", config_data.get("shop_address", ""))
                    shop_phone = thermal_cfg.get("phone", config_data.get("shop_phone", ""))
        except Exception as e:
            print(f"Erreur de lecture de configuration: {e}")

        if not printer_name:
            QMessageBox.warning(self, "Erreur", "Veuillez configurer l'imprimante thermique dans les paramètres.")
            return

        company_info = []
        if shop_address:
            company_info.append(f"العنوان: {shop_address}")
        if shop_phone:
            company_info.append(f"الهاتف: {shop_phone}")

        # 2. تجهيز البيانات في قاموس (Dictionary)
        print_data = {
            "type": "repair_ticket",
            "printer_name": printer_name,
            "theme": "default", 
            "language": "ar",
            "companyName": shop_name,
            "companyInfo": company_info,
            "clientName": data.get('client_name', ''),
            "taskType": data.get('task_type', ''),
            "itemDesc": data.get('item_description', ''),
            "weightIn": float(data.get('weight_in', 0)), # تحويل الوزن العشري
            "date": datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
        }

        # 3. استدعاء دوال الطباعة المباشرة من ملفاتك
        try:
            
            # 🟢 الحل الجذري: إضافة المجلد الرئيسي للمشروع إلى مسارات بايثون
            # الانتقال 3 مجلدات للخلف للوصول للمسار الرئيسي للمشروع (حيث تتواجد utils.py)
            root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
            if root_dir not in sys.path:
                sys.path.insert(0, root_dir)

            # الآن يمكن لبايثون الاستيراد بدون مشكلة No module named 'utils'
            from utils import calculate_and_print
            from ...tools.print_functions import print_repair_ticket
            
            # تنفيذ الطباعة المباشرة عبر مكتبات ويندوز (win32print)
            calculate_and_print(
                data=print_data, 
                print_function=print_repair_ticket, 
                doc_name="وصل ورشة", 
                printer_name=printer_name, 
                theme="default", 
                language="ar"
            )
            QMessageBox.information(self, "Succès", f"Impression lancée vers : {printer_name}")
            
        except ImportError as e:
            QMessageBox.critical(self, "Erreur d'importation", 
                                 "Assurez-vous que les fichiers 'utils.py' et 'print_functions.py' sont accessibles.\n"
                                 f"Détails: {e}")
        except Exception as e:
            QMessageBox.critical(self, "Erreur d'impression", f"Échec de l'impression directe.\n\nDétails: {str(e)}")

    def add_repair(self):
        if hasattr(self, "show_form_error"):
            self.show_form_error("")
        client = self.inp_client_name.text().strip()
        phone = self.inp_client_phone.text().strip()
        desc = self.inp_item_desc.text().strip()
        
        task_type = self.combo_task_type.currentText()
        task_desc = self.inp_task_desc.text().strip()
        
        w_in = self.spin_weight_in.value()
        price = self.spin_client_price.value()
        date_del = self.date_delivery.date().toPython()
        artisan_id = None
        artisan_name = ""
        combo_artisan = getattr(self, "combo_initial_artisan", None)
        if combo_artisan is not None:
            artisan_id = combo_artisan.currentData()
            artisan_name = combo_artisan.currentText() if artisan_id else ""
        
        if not client or not desc:
            message = "Nom du client et article sont obligatoires. Completez les champs marques avant de creer la fiche."
            if hasattr(self, "show_form_error"):
                self.show_form_error(message)
            QMessageBox.warning(self, "Attention", message)
            return

        payload = {
            "client_name": client,
            "client_phone": phone,
            "item_description": desc,
            "task_type": task_type,
            "task_description": task_desc,
            "weight_in": w_in,
            "client_price": price,
            "expected_delivery": date_del,
            "artisan_name": artisan_name,
        }
        if isinstance(self, QWidget) and not confirm_repair_summary(
            self,
            "Confirmer la fiche reparation",
            build_repair_creation_summary(payload),
        ):
            return

        new_id = self.manager.repairs.add_repair(
            client_name=client, 
            item_description=desc, 
            client_phone=phone, 
            task_type=task_type, 
            task_description=task_desc, 
            weight_in=w_in, 
            client_price=price, 
            expected_delivery=date_del
        )
        
        if new_id:
            if artisan_id:
                if not self.manager.repairs.send_to_artisan(new_id, artisan_id):
                    QMessageBox.warning(
                        self,
                        "Attention",
                        "La fiche a ete creee, mais l'envoi a l'artisan a echoue. Selectionnez la fiche puis utilisez Envoyer Artisan.",
                    )
            QMessageBox.information(self, "Succès", "Réparation ajoutée avec succès.")
            self.clear_form()
            self.refresh_data()
    
    def action_edit_repair(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        dlg = EditRepairDialog(data, self)
        if dlg.exec():
            try:
                name, phone, desc, t_type, t_desc, w_in, w_out, labor, price = dlg.get_data()
                success = self.manager.repairs.update_repair(data['id'], name, phone, desc, t_type, t_desc, w_in, w_out, labor, price)
            except ValueError:
                name, phone, desc, w_in, w_out, labor, price = dlg.get_data()
                success = self.manager.repairs.update_repair(
                    data['id'], name, phone, desc, 
                    data.get('task_type', 'Reparation'), data.get('task_description', ''), 
                    w_in, w_out, labor, price
                )
            
            if success:
                self.load_data()
                QMessageBox.information(self, "Succès", "Mise à jour effectuée.")

    def action_show_details(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        dlg = RepairDetailsDialog(data, self)
        dlg.exec()

    def action_send_to_artisan(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        all_suppliers = self.manager.suppliers.get_all_suppliers()
        only_artisans = [s for s in all_suppliers if s.get('supplier_type') in ['ARTISAN', 'BOTH']]
        
        dlg = SelectArtisanDialog(only_artisans, self)
        if dlg.exec():
            artisan_id = dlg.get_selected_artisan()
            if artisan_id:
                artisan_name = dlg.get_selected_artisan_name()
                if isinstance(self, QWidget) and not confirm_repair_summary(
                    self,
                    "Confirmer l'envoi artisan",
                    build_status_transition_summary(
                        data,
                        target_status="SentToArtisan",
                        action_label="Envoyer la piece a l'artisan",
                        artisan_name=artisan_name,
                    ),
                ):
                    return
                if self.manager.repairs.send_to_artisan(data['id'], artisan_id):
                    self.load_data()
                    QMessageBox.information(self, "Succès", "Envoyé à l'artisan.")

    def action_receive_from_artisan(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        repair_id = data['id']
        artisan_id = data.get('artisan_id')
        artisan_name = data.get('artisan_name', 'Artisan')
        w_in = float(data.get('weight_in', 0))
        
        locations = self.manager.treasury.get_all_locations(only_active=True)
        currencies = self.manager.currencies.get_all_currencies()
        
        or_currency_id = next((c['id'] for c in currencies if c['code'] == 'OR'), None)
        arg_currency_id = next((c['id'] for c in currencies if c['code'] == 'ARG'), None)
        
        if or_currency_id is None or arg_currency_id is None:
            QMessageBox.critical(self, "Erreur système", "Les devises 'OR' ou 'ARG' n'existent pas dans la base de données!")
            return

        dlg = ReceiveFromArtisanDialog(w_in, locations, currencies, self)
        if dlg.exec():
            res = dlg.get_data()
            if isinstance(self, QWidget) and not confirm_repair_summary(
                self,
                "Confirmer le retour artisan",
                build_artisan_receipt_summary(data, res),
            ):
                return
            operator_id = active_user_id.get()
            if artisan_id and not operator_id:
                QMessageBox.warning(
                    self, "Erreur", "Une session utilisateur authentifiee est requise."
                )
                return
            
            metal_code = res['metal_code']
            metal_curr_id = or_currency_id if metal_code == 'OR' else arg_currency_id
            metal_name = "Or" if metal_code == 'OR' else "Argent"
            
            if artisan_id:
                debt_items = []
                
                if res['labor_cost'] > 0:
                    debt_items.append({
                        'mode': 'MONEY',
                        'source_id': res['currency_id'], 
                        'source_name': f"Main d'oeuvre (Rép #{repair_id})",
                        'value': res['labor_cost']
                    })
                    
                if res['metal_diff'] != 0:
                    if res['is_cash_convert']:
                        debt_items.append({
                            'mode': 'MONEY',
                            'source_id': res['currency_id'], 
                            'source_name': f"Compensation {metal_name} ({res['metal_diff']:+.2f}g)",
                            'value': res['metal_cash_value'] 
                        })
                    else:
                        debt_items.append({
                            'mode': 'METAL',
                            'source_id': metal_curr_id, 
                            'source_name': f"Ecart {metal_name} (Rép #{repair_id})",
                            'value': res['metal_diff']
                        })
                
                if debt_items:
                    self.manager.suppliers.process_multi_mode_settlement(
                        artisan_id, 
                        {
                            'items': debt_items,
                            'coffre_id': None,
                            'apply_to_coffre': False,
                            'is_purchase': True
                        }, 
                        user_id=operator_id,
                        artisan_compatibility=True,
                    )
            
            if res['pay_now'] and res['total_money_due'] != 0 and artisan_id:
                payment_items = [{
                    'mode': 'MONEY',
                    'source_id': res['currency_id'],
                    'source_name': f"Règlement Immédiat (Rép #{repair_id})",
                    'value': res['total_money_due']
                }]
                
                self.manager.suppliers.process_multi_mode_settlement(
                    artisan_id, 
                    {
                        'items': payment_items,
                        'coffre_id': res['source_id'],
                        'apply_to_coffre': True,
                        'is_purchase': False
                    }, 
                    user_id=operator_id,
                    artisan_compatibility=True,
                )
            
            if self.manager.repairs.receive_from_artisan(repair_id, res['weight_out'], res['labor_cost']):
                self.load_data()
                QMessageBox.information(self, "Succès", "Réception validée et compte artisan mis à jour.")

    def action_deliver_to_client(self):
        row = self.table.currentRow()
        if row < 0: return
        data = self.table.item(row, 0).data(Qt.UserRole)
        
        repair_id = data['id']
        client_name = data.get('client_name', 'Client')
        try: 
            client_price = float(data.get('client_price', 0))
        except: 
            client_price = 0.0
            
        locations = self.manager.treasury.get_all_locations(only_active=True)
        currencies = self.manager.currencies.get_all_currencies()
        
        dlg = DeliverToClientDialog(repair_id, client_name, client_price, locations, currencies, self)
        
        if dlg.exec():
            res = dlg.get_data()
            if isinstance(self, QWidget) and not confirm_repair_summary(
                self,
                "Confirmer la livraison client",
                build_delivery_summary(
                    data,
                    res,
                    currency_code=res.get("currency_code", ""),
                    location_name=res.get("location_name", ""),
                ),
            ):
                return
            
            if self.manager.repairs.deliver_to_client(repair_id):
                if res['pay_now'] and res['amount'] > 0:
                    try:
                        self.manager.cash_box.add_transaction(
                            location_id=res['location_id'], 
                            currency_id=res['currency_id'], 
                            amount=res['amount'],
                            transaction_type='SERVICE',
                            description=f"Paiement Réparation #{repair_id}: {client_name}"
                        )
                    except Exception as e:
                        QMessageBox.warning(self, "Attention", f"L'enregistrement en caisse a échoué: {str(e)}")
                        
                self.load_data()
                if isinstance(self, QWidget):
                    QMessageBox.information(self, "Succès", "Réparation livrée au client.")

    def on_table_click(self):
        self.update_buttons_state()

    def update_buttons_state(self):
        row = self.table.currentRow()
        has_selection = (row >= 0)
        
        self.btn_edit.setEnabled(has_selection)
        self.btn_details.setEnabled(has_selection) 
        self.btn_print.setEnabled(has_selection) 
        
        if not has_selection:
            self.btn_send.setEnabled(False)
            self.btn_receive.setEnabled(False)
            self.btn_deliver.setEnabled(False)
            return
            
        data = self.selected_repair_data() if hasattr(self, "selected_repair_data") else None
        status = (data or {}).get("status")
        if not status:
            status_item = None
            for column in (7, 6):
                try:
                    status_item = self.table.item(row, column) if hasattr(self.table, "item") else None
                    if status_item is not None:
                        break
                except Exception:
                    status_item = None
            status = status_item.data(Qt.UserRole) if status_item is not None else None
            if not status and status_item is not None:
                status = status_item.text()
        if status == 'Received':
            self.btn_send.setEnabled(True); self.btn_receive.setEnabled(False); self.btn_deliver.setEnabled(False)
        elif status == 'SentToArtisan':
            self.btn_send.setEnabled(False); self.btn_receive.setEnabled(True); self.btn_deliver.setEnabled(False)
        elif status == 'Ready':
            self.btn_send.setEnabled(False); self.btn_receive.setEnabled(False); self.btn_deliver.setEnabled(True)
        else:
            self.btn_send.setEnabled(False); self.btn_receive.setEnabled(False); self.btn_deliver.setEnabled(False)

    def filter_table(self):
        text = self.search_input.text().strip().lower()
        for row in range(self.table.rowCount()):
            values = []
            for column in range(10):
                try:
                    item = self.table.item(row, column)
                    if item is not None:
                        values.append(item.text())
                except Exception:
                    continue
            try:
                data = self.table.item(row, 0).data(Qt.UserRole)
            except Exception:
                data = None
            if isinstance(data, dict):
                values.extend(
                    str(data.get(key, "") or "")
                    for key in (
                        "id",
                        "client_name",
                        "client_phone",
                        "item_description",
                        "task_type",
                        "task_description",
                        "artisan_name",
                        "status",
                    )
                )
            haystack = " ".join(values).lower()
            self.table.setRowHidden(row, bool(text and text not in haystack))

    def clear_form(self):
        self.inp_client_name.clear()
        self.inp_client_phone.clear()
        self.inp_item_desc.clear()
        self.combo_task_type.setCurrentIndex(0) 
        self.inp_task_desc.clear()              
        self.spin_weight_in.setValue(0)
        self.spin_client_price.setValue(0)
        combo_artisan = getattr(self, "combo_initial_artisan", None)
        if combo_artisan is not None:
            combo_artisan.setCurrentIndex(0)
        if hasattr(self, "show_form_error"):
            self.show_form_error("")
        self.inp_client_name.setFocus()

