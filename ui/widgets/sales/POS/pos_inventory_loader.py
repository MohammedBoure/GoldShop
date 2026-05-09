from PySide6.QtWidgets import QMessageBox, QDialog
from PySide6.QtCore import Qt, QStringListModel, QEvent, QTimer


class POSInventoryLoader:
    """
    Mixin — تحميل المخزون في ذاكرة التخزين المؤقت،
    معالجة الباركود، الاستكمال التلقائي، فلتر الوزن.
    يعتمد على: self.manager, self.products_cache,
               self.inp_barcode, self.product_completer,
               self.filter_min_weight, self.filter_max_weight,
               self.btn_weight_filter
    """

    # ------------------------------------------------------------------ cache
    def load_inventory_cache(self):
        self.products_cache = {}
        completer_list = []
        is_filter_active = (
            self.filter_min_weight is not None
            and self.filter_max_weight is not None
        )

        try:
            items = self.manager.inventory.get_inventory_paginated(
                limit=10000, offset=0, show_zero_stock=False
            )[0]

            for item in items:
                code = str(item.get('barcode') or '').strip()
                name = str(item.get('name') or '').strip()

                metal_str = str(
                    item.get('metal_type_name') or
                    item.get('metal_name') or
                    item.get('metal_type') or ''
                ).strip()
                if metal_str:
                    name = f"{name} [{metal_str}]"

                item_type = item.get('item_type', 'WEIGHT')
                is_weight_item = (item_type == 'WEIGHT')
                current_weight = float(
                    item.get('remaining_weight') or item.get('weight') or 0.0
                )

                if is_filter_active:
                    if not is_weight_item:
                        continue
                    if not (self.filter_min_weight <= current_weight <= self.filter_max_weight):
                        continue

                if code:
                    self.products_cache[code] = item
                    if is_weight_item:
                        display_str = f"{code} | {name} | {current_weight:.2f}g"
                    else:
                        display_str = f"{code} | {name}"
                    completer_list.append(display_str)

        except Exception as e:
            print(f"Erreur Cache: {e}")

        model = QStringListModel(completer_list)
        self.product_completer.setModel(model)

    # ------------------------------------------------------------------ weight filter
    def open_weight_filter(self):
        from ..weight_filter_dialog import WeightFilterDialog
        dlg = WeightFilterDialog(self.filter_min_weight, self.filter_max_weight, self)

        if dlg.exec() == QDialog.Accepted:
            if dlg.cleared:
                self.filter_min_weight = None
                self.filter_max_weight = None
                self.btn_weight_filter.setStyleSheet(
                    "background-color: #7f8c8d; border-radius: 6px;"
                )
            else:
                self.filter_min_weight = dlg.val_min
                self.filter_max_weight = dlg.val_max
                self.btn_weight_filter.setStyleSheet(
                    "background-color: #e67e22; border-radius: 6px;"
                )

            self.load_inventory_cache()
            self.inp_barcode.setFocus()

    # ------------------------------------------------------------------ barcode input
    def eventFilter(self, obj, event):
        if obj == self.inp_barcode and event.type() == QEvent.Type.KeyPress:
            text = event.text()
            if text:
                azerty_map = str.maketrans("&é\"'(-è_çà", "1234567890")
                corrected_text = text.translate(azerty_map).upper()
                if text != corrected_text:
                    self.inp_barcode.insert(corrected_text)
                    return True
        return super().eventFilter(obj, event)

    def on_text_changed_auto_add(self, text):
        text = text.strip()
        if not text:
            return
        if text in self.products_cache:
            self.process_barcode(text)

    def on_completer_activated(self, text):
        if " | " in text:
            barcode = text.split(" | ")[0].strip()
            self.inp_barcode.blockSignals(True)
            self.inp_barcode.setText(barcode)
            self.inp_barcode.blockSignals(False)
            self.process_barcode(barcode)

    def on_barcode_entered(self):
        text = self.inp_barcode.text().strip()
        if not text:
            return
        barcode = text
        if " | " in text:
            barcode = text.split(" | ")[0].strip()
        self.process_barcode(barcode)

    def open_numpad_for_barcode(self):
        from ui.tools.virtual_numpad import VirtualNumpad
        pad = VirtualNumpad("Saisir Code", allow_decimal=False, parent=self)
        if pad.exec() == QDialog.Accepted:
            val = pad.get_value()
            if val:
                self.inp_barcode.setText(val)
                self.on_barcode_entered()

    def force_clear_barcode(self):
        self.inp_barcode.blockSignals(True)
        self.inp_barcode.clear()
        self.inp_barcode.blockSignals(False)
        self.inp_barcode.setFocus()

    # ------------------------------------------------------------------ process
    def process_barcode(self, barcode):
        # 🟢 خدعة برمجية: كسر العزل (Transaction Isolation) لإجبار MySQL على جلب السعر الجديد فوراً
        try:
            with self.manager.db.get_db_connection() as conn:
                conn.commit()
        except:
            pass

        # 1. جلب المنتج من خلال الـ Manager
        item = self.manager.inventory.get_item_by_barcode(barcode)

        if item:
            # 2. معالجة حسابات المنتج المحجوز جزئياً (Acompte)
            if item.get('status') == 'Partially_Sold':
                debt_info = self.manager.sale_items.get_item_debt_details(item['id'])
                if debt_info:
                    item.update(debt_info)

            # 3. التحقق من توفر المنتج للبيع
            if item.get('status') not in ['Available', 'Partially_Sold']:
                QMessageBox.warning(
                    self, "Attention",
                    f"L'article '{barcode}' n'est pas disponible pour la vente.\n"
                    f"Statut actuel : {item.get('status')}"
                )
                self.force_clear_barcode()
                return

            # 4. إضافة المنتج للسلة
            self.add_item_to_cart_logic(item)

            if self.product_completer.popup().isVisible():
                self.product_completer.popup().hide()

            self.force_clear_barcode()
            QTimer.singleShot(0, self.force_clear_barcode)
        else:
            # المنتج غير موجود
            QMessageBox.warning(
                self, "Article Introuvable",
                f"Le code '{barcode}' n'existe pas dans la base de données."
            )
            self.inp_barcode.setFocus()
            self.inp_barcode.selectAll()