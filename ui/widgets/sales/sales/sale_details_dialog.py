# ui/widgets/sales/sale_details_dialog.py

import os
import json
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton, QLabel, QLineEdit, QWidget, QMessageBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

# استيراد واجهة الطباعة وأداة الطباعة المباشرة
from ui.dialogs.printer_label import LabelPrintPreviewDialog, LocalLabelPrinter 


class SaleDetailsDialog(QDialog):
    def __init__(self, manager, details, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.details = details
        self.setWindowTitle(f"🔍 Détails de la Vente #{details.get('id', 0):05d}")
        
        # 🟢 قمنا بزيادة عرض النافذة لتتسع للمعلومات الإضافية بشكل مريح
        self.resize(1050, 550) 
        
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; }
            QLabel { color: #2c3e50; }
            QTableWidget { 
                border: 1px solid #eee; 
                border-radius: 8px; 
                background-color: white;
            }
            QHeaderView::section { 
                background-color: #f8f9fa; 
                color: #7f8c8d; 
                font-weight: bold; 
                padding: 10px; 
                border-bottom: 2px solid #eee;
            }
        """)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # --- Header Info ---
        info_layout = QHBoxLayout()
        client_name = self.details.get('client_name') or 'Passager'
        date_str = str(self.details.get('sale_date', ''))
        lbl_info = QLabel(f"<b>Client :</b> {client_name}<br><b>Date :</b> {date_str}")
        lbl_info.setStyleSheet("font-size: 15px;")
        info_layout.addWidget(lbl_info)
        info_layout.addStretch()
        layout.addLayout(info_layout)

        # --- Items Table ---
        items = self.details.get('items', [])
        self.table = QTableWidget(len(items), 6)
        
        # 🟢 تحديث أسماء الأعمدة
        self.table.setHorizontalHeaderLabels(["Code-barres", "Article & Détails", "Type", "Qté / Poids", "Sous-Total", "Actions"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.verticalHeader().setVisible(False)

        header = self.table.horizontalHeader()
        for i in range(6):
            header.setSectionResizeMode(i, QHeaderView.ResizeToContents if i != 1 else QHeaderView.Stretch)

        for row, item in enumerate(items):
            inv_id = item.get('inventory_id')
            barcode = item.get('barcode') or item.get('inventory_barcode') or 'N/A'
            name = item.get('item_name') or item.get('name') or 'Article'
            sold_weight = float(item.get('sold_weight') or 0)
            sold_qty = item.get('sold_quantity') or 1
            sold_price = float(item.get('sold_price') or 0)

            # 🟢 جلب البيانات الكاملة من المخزون وتجهيزها للعرض
            full_data = None
            details_str = ""
            if inv_id:
                full_data = self.manager.inventory.get_item_by_id(inv_id)
                if full_data:
                    cat = full_data.get('category_name') or "N/A"
                    metal = full_data.get('metal_type_name') or "N/A"
                    supp = full_data.get('supplier_name') or "N/A"
                    # دمج الصنف، العيار، والمورد في سطر واحد
                    details_str = f"Cat: {cat}  |  Métal: {metal}  |  Fourn: {supp}"

            # دمج اسم المنتج مع تفاصيله ليظهر في سطرين داخل الخلية
            display_name = f"{name}\n{details_str}" if details_str else name

            txt_barcode = QLineEdit(str(barcode))
            txt_barcode.setReadOnly(True)
            txt_barcode.setFrame(False)
            txt_barcode.setAlignment(Qt.AlignCenter)
            txt_barcode.setStyleSheet("background: transparent; color: #2980b9; font-weight: bold; font-family: Consolas;")

            item_name_widget = QTableWidgetItem(display_name)
            item_name_widget.setFont(QFont("Arial", 10, QFont.Bold if not details_str else QFont.Normal))

            # 🟢 إعداد عمود الأزرار (أكشن)
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(5, 0, 5, 0)
            action_layout.setSpacing(8)
            action_layout.setAlignment(Qt.AlignCenter)

            # زر التفاصيل الشاملة
            btn_info = QPushButton("ℹ️")
            btn_info.setFixedSize(35, 35)
            btn_info.setCursor(Qt.PointingHandCursor)
            btn_info.setToolTip("Voir toutes les informations de l'article")
            btn_info.setStyleSheet("background-color: #3498db; color: white; border-radius: 4px; font-size: 15px;")
            btn_info.clicked.connect(lambda chk=False, data=full_data, item_inv=item: self.show_full_item_info(data, item_inv))

            # زر الطباعة الفردي
            btn_print_single = QPushButton("🖨️")
            btn_print_single.setFixedSize(35, 35)
            btn_print_single.setCursor(Qt.PointingHandCursor)
            btn_print_single.setToolTip("Imprimer l'étiquette")
            btn_print_single.setStyleSheet("background-color: #f39c12; color: white; border-radius: 4px; font-size: 14px;")
            btn_print_single.clicked.connect(lambda chk=False, itm=item: self.open_single_barcode_dialog(itm))

            action_layout.addWidget(btn_info)
            action_layout.addWidget(btn_print_single)

            self.table.setCellWidget(row, 0, txt_barcode)
            self.table.setItem(row, 1, item_name_widget)
            self.table.setItem(row, 2, QTableWidgetItem("Poids" if sold_weight > 0 else "Pièce"))
            self.table.setItem(row, 3, QTableWidgetItem(f"{sold_weight:.2f} g" if sold_weight > 0 else f"{sold_qty} pcs"))
            self.table.setItem(row, 4, QTableWidgetItem(f"{sold_price:,.2f} DA"))
            self.table.setCellWidget(row, 5, action_widget)
            
            # زيادة ارتفاع السطر ليتسع للنص المزدوج
            self.table.setRowHeight(row, 55)  

        layout.addWidget(self.table)

        # --- Summary ---
        summary_layout = QVBoxLayout()
        summary_layout.setAlignment(Qt.AlignRight)
        net = float(self.details.get('final_amount') or 0)
        paid = float(self.details.get('paid_amount') or 0)
        
        lbl_net = QLabel(f"Net à Payer : <b>{net:,.2f} DA</b>")
        lbl_net.setStyleSheet("font-size: 16px;")
        lbl_paid = QLabel(f"Versement : <span style='color:#27ae60;'><b>{paid:,.2f} DA</b></span>")
        lbl_paid.setStyleSheet("font-size: 16px;")
        
        summary_layout.addWidget(lbl_net)
        summary_layout.addWidget(lbl_paid)
        layout.addLayout(summary_layout)

        # --- Bottom Buttons ---
        buttons_layout = QHBoxLayout()
        buttons_layout.setAlignment(Qt.AlignCenter)
        buttons_layout.setSpacing(15)

        self.btn_print_all = QPushButton("🖨️ Tout Imprimer (Direct)")
        self.btn_print_all.setFixedSize(280, 45)
        self.btn_print_all.setStyleSheet("background-color: #2980b9; color: white; border-radius: 8px; font-weight: bold; font-size: 14px;")
        self.btn_print_all.clicked.connect(self.open_all_barcodes_dialog)

        btn_close = QPushButton("Fermer")
        btn_close.setFixedSize(120, 45)
        btn_close.setStyleSheet("background-color: #34495e; color: white; border-radius: 8px; font-weight: bold;")
        btn_close.clicked.connect(self.accept)

        buttons_layout.addWidget(self.btn_print_all)
        buttons_layout.addWidget(btn_close)
        layout.addLayout(buttons_layout)

    # ---------------------------------------------------------
    # Methods
    # ---------------------------------------------------------

    def show_full_item_info(self, full_data, sale_item):
        """إظهار جميع معلومات المنتج الممكنة في نافذة منبثقة أنيقة"""
        if not full_data:
            QMessageBox.information(self, "Information", "Les détails complets sont indisponibles. L'article a peut-être été supprimé du stock.")
            return
            
        # 🟢 تنسيق HTML لعرض البيانات بشكل احترافي ومنظم
        info_html = f"""
        <div style='font-size: 14px; line-height: 1.6; min-width: 400px;'>
            <h3 style='color: #2980b9; margin-bottom: 5px;'>Informations Générales</h3>
            <b>Code-barres :</b> {full_data.get('barcode', 'N/A')}<br>
            <b>Désignation :</b> {full_data.get('name', 'N/A')}<br>
            <b>Catégorie :</b> <span style='color: #d35400;'>{full_data.get('category_name') or 'N/A'}</span><br>
            <b>Métal (Titre) :</b> <span style='color: #8e44ad;'>{full_data.get('metal_type_name') or 'N/A'}</span><br>
            <b>Fournisseur :</b> <span style='color: #27ae60;'>{full_data.get('supplier_name') or 'N/A'}</span><br>
            <b>Emplacement :</b> {full_data.get('location_name') or 'N/A'}<br>
            <hr style='border: 1px solid #bdc3c7;'>
            
            <h3 style='color: #2980b9; margin-bottom: 5px;'>Détails Techniques & Vente</h3>
            <b>Type de produit :</b> {full_data.get('item_type', 'N/A')}<br>
            <b>Poids initial (Stock) :</b> {full_data.get('weight', 0)} g<br>
            <b>Poids vendu (Ici) :</b> <span style='color: #c0392b;'><b>{sale_item.get('sold_weight', 0)} g</b></span><br>
            <b>Coût du Métal (/g) :</b> {full_data.get('metal_cost_per_gram', 0):,.2f} DA<br>
            <b>Coût de Façon (/g) :</b> {full_data.get('labor_cost_per_gram', 0):,.2f} DA<br>
            <b>Marge (Bénéfice) :</b> {full_data.get('profit_margin', 0)} ({full_data.get('margin_type', 'FIXED')})<br>
            <hr style='border: 1px solid #bdc3c7;'>
            
            <b>Date d'ajout au stock :</b> {full_data.get('created_at', 'Inconnue')}<br>
            <b>Statut actuel en base :</b> <b>{full_data.get('status', 'N/A')}</b><br>
        </div>
        """
        
        msg = QMessageBox(self)
        msg.setWindowTitle(f"Détails Complets - {full_data.get('barcode', '')}")
        msg.setText(info_html)
        msg.setIcon(QMessageBox.Information)
        msg.exec()

    def get_label_config(self):
        cfg = {}
        if os.path.exists("config.json"):
            try:
                with open("config.json", 'r', encoding='utf-8') as f:
                    cfg = json.load(f)
            except Exception:
                pass
        if "label_config" in cfg:
            return cfg["label_config"]
            
        return {
            "printer_name": cfg.get("barcode_printer", ""),
            "label": {"width_mm": 50, "height_mm": 30, "gap_mm": 2},
            "print_area": {"x_pos_mm": 0, "y_pos_mm": 0},
            "elements": {
                "product_name": {"show": True, "font_size": 12, "center_x_mm": 25, "y_pos_mm": 3},
                "barcode": {"show": True, "center_x_mm": 25, "y_pos_mm": 8, "module_width_mm": 0.2, "height_mm": 10},
                "barcode_text": {"show": True, "font_size": 10, "center_x_mm": 25, "y_pos_mm": 19},
                "price": {"show": True, "font_size": 12, "center_x_mm": 25, "y_pos_mm": 24},
                "weight": {"show": True, "font_size": 10, "center_x_mm": 25, "y_pos_mm": 27, "decimals": 2}
            }
        }

    def open_single_barcode_dialog(self, single_item):
        config = self.get_label_config()
        inv_id = single_item.get('inventory_id')
        item_to_pass = dict(single_item) 
        
        if inv_id:
            full_data = self.manager.inventory.get_item_by_id(inv_id)
            if full_data:
                full_data['selling_price'] = single_item.get('sold_price', full_data.get('selling_price'))
                full_data['weight'] = single_item.get('sold_weight', full_data.get('weight'))
                item_to_pass = full_data

        dlg = LabelPrintPreviewDialog(config, item_to_pass, self)
        dlg.exec()

    def open_all_barcodes_dialog(self):
        items_to_print = self.details.get('items', [])
        if not items_to_print:
            return
            
        config = self.get_label_config()
        printer_name = config.get("printer_name", "")
        
        if not printer_name:
            QMessageBox.warning(self, "Imprimante Introuvable", "Veuillez configurer le nom de l'imprimante code-barres dans les paramètres.")
            return
            
        success_count = 0
        for item in items_to_print:
            inv_id = item.get('inventory_id')
            item_to_pass = dict(item)
            
            if inv_id:
                full_data = self.manager.inventory.get_item_by_id(inv_id)
                if full_data:
                    full_data['selling_price'] = item.get('sold_price', full_data.get('selling_price'))
                    full_data['weight'] = item.get('sold_weight', full_data.get('weight'))
                    item_to_pass = full_data
                    
            try:
                img = LocalLabelPrinter.create_jewelry_label(config, item_to_pass)
                tspl_data = LocalLabelPrinter.get_tspl_for_image(config, img, copies=1)
                success, msg = LocalLabelPrinter.send_to_printer(printer_name, tspl_data)
                if success:
                    success_count += 1
            except Exception as e:
                print(f"Erreur d'impression lot pour {item_to_pass.get('barcode')}: {e}")
                
        QMessageBox.information(
            self, 
            "Impression Terminée", 
            f"✅ {success_count}/{len(items_to_print)} étiquettes ont été envoyées à l'imprimante."
        )