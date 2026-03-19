# ui/widgets/settings/label_printer_tab.py

import io
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QCheckBox, 
    QLabel, QDoubleSpinBox, QSpinBox, QScrollArea, QComboBox, QPushButton,
    QMessageBox, QLineEdit
)
from PySide6.QtPrintSupport import QPrinterInfo 
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtCore import Qt, QTimer

# Drawing, Barcode, and Printing libraries
from PIL import Image, ImageDraw, ImageFont, ImageOps
import barcode
from barcode.writer import ImageWriter
import win32print

class LabelPrinterSettingsTab(QWidget):
    def __init__(self, label_config, save_callback):
        super().__init__()
        self.cfg = label_config 
        self.save_callback = save_callback
        self.DPI_MULTIPLIER = 8 # 203 DPI (8 dots per mm)
        
        self._ensure_config_defaults()
        
        # Timer for updating the preview without lagging the UI
        self.preview_timer = QTimer()
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(200) 
        self.preview_timer.timeout.connect(self.generate_preview)

        self.init_ui()
        self.connect_signals_for_preview()
        self.generate_preview() 

    def _ensure_config_defaults(self):
        """Ensures all new keys exist in the configuration to prevent KeyErrors."""
        if "elements" not in self.cfg:
            self.cfg["elements"] = {}
            
        elements_defaults = {
            "product_name": {"show": True, "center_x_mm": 20, "y_pos_mm": 3, "font_size": 12, "font_family": "arial.ttf"},
            "category": {"show": True, "center_x_mm": 10, "y_pos_mm": 9, "font_size": 10, "font_family": "arial.ttf"},
            "price": {"show": True, "center_x_mm": 20, "y_pos_mm": 8, "font_size": 14, "font_family": "arial.ttf"},
            "static_text": {"show": True, "text": "Moussi", "center_x_mm": 20, "y_pos_mm": 1, "font_size": 10, "font_family": "arial.ttf"},
            "model_name": {"show": True, "center_x_mm": 10, "y_pos_mm": 12, "font_size": 10, "font_family": "arial.ttf"},
            "metal_type": {"show": True, "center_x_mm": 30, "y_pos_mm": 12, "font_size": 10, "font_family": "arial.ttf"},
            "barcode": {"show": True, "center_x_mm": 20, "y_pos_mm": 16, "module_width_mm": 0.2, "height_mm": 6},
            "barcode_text": {"show": True, "center_x_mm": 20, "y_pos_mm": 22, "font_size": 10, "font_family": "arial.ttf"},
            "weight": {"show": True, "center_x_mm": 20, "y_pos_mm": 15, "font_size": 10, "font_family": "arial.ttf", "prefix": "Poids: ", "suffix": " g", "decimals": 2}
        }

        for key, defaults in elements_defaults.items():
            if key not in self.cfg["elements"]:
                self.cfg["elements"][key] = defaults
            else:
                for sub_key, sub_val in defaults.items():
                    if sub_key not in self.cfg["elements"][key]:
                        self.cfg["elements"][key][sub_key] = sub_val

    def _create_double_spinbox(self, value, min_v=-100, max_v=200, step=0.5, dec=2):
        sb = QDoubleSpinBox()
        sb.setRange(min_v, max_v)
        sb.setSingleStep(step)
        sb.setDecimals(dec)
        sb.setValue(float(value))
        return sb

    def _create_spinbox(self, value, min_v=0, max_v=100):
        sb = QSpinBox()
        sb.setRange(min_v, max_v)
        sb.setValue(int(value))
        return sb
        
    def _create_font_combobox(self, current_font):
        cmb = QComboBox()
        # Common fonts that are usually available on Windows systems
        fonts = ["arial.ttf", "tahoma.ttf", "times.ttf", "cour.ttf", "calibri.ttf", "segoeui.ttf", "comic.ttf"]
        cmb.addItems(fonts)
        if current_font in fonts:
            cmb.setCurrentText(current_font)
        else:
            cmb.setCurrentText("arial.ttf")
        return cmb

    def get_system_printers(self):
        return QPrinterInfo.availablePrinterNames()

    def init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setSpacing(15)
        
        # ==========================================
        # Left Panel: Settings
        # ==========================================
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)
        layout.setSpacing(15)

        # 0. Printer Selection
        grp_printer = QGroupBox("🖨️ Choix de l'imprimante (Étiquettes)")
        form_printer = QFormLayout(grp_printer)
        self.cmb_label_printer = QComboBox()
        self.cmb_label_printer.addItems(self.get_system_printers())
        self.cmb_label_printer.setCurrentText(self.cfg.get("printer_name", ""))
        self.cmb_label_printer.setMinimumHeight(30)
        form_printer.addRow("Imprimante:", self.cmb_label_printer)
        layout.addWidget(grp_printer)

        # 1. Label Dimensions
        grp_label = QGroupBox("📏 Dimensions de l'étiquette (mm)")
        form_label = QFormLayout(grp_label)
        self.lbl_w = self._create_double_spinbox(self.cfg["label"]["width_mm"])
        self.lbl_h = self._create_double_spinbox(self.cfg["label"]["height_mm"])
        self.lbl_gap = self._create_double_spinbox(self.cfg["label"]["gap_mm"])
        form_label.addRow("Largeur (Width):", self.lbl_w)
        form_label.addRow("Hauteur (Height):", self.lbl_h)
        form_label.addRow("Espace (Gap):", self.lbl_gap)
        layout.addWidget(grp_label)

        # 2. Print Offset
        grp_offset = QGroupBox("🎯 Ajustement de l'impression sur papier")
        form_offset = QFormLayout(grp_offset)
        self.off_x = self._create_double_spinbox(self.cfg["print_area"]["x_pos_mm"])
        self.off_y = self._create_double_spinbox(self.cfg["print_area"]["y_pos_mm"])
        form_offset.addRow("Décalage X (mm):", self.off_x)
        form_offset.addRow("Décalage Y (mm):", self.off_y)
        layout.addWidget(grp_offset)

        # 3. Elements Positioning
        grp_elements = QGroupBox("✏️ Positionnement des éléments")
        v_elements = QVBoxLayout(grp_elements)

        # -- Static Text --
        e_static = self.cfg["elements"]["static_text"]
        form_static = QFormLayout()
        self.chk_static_show = QCheckBox("Afficher texte statique (ex: Nom Boutique)")
        self.chk_static_show.setChecked(e_static["show"])
        self.static_text_input = QLineEdit(e_static["text"])
        self.static_cx = self._create_double_spinbox(e_static["center_x_mm"])
        self.static_y = self._create_double_spinbox(e_static["y_pos_mm"])
        self.static_font = self._create_spinbox(e_static["font_size"], 1, 50)
        self.static_font_family = self._create_font_combobox(e_static["font_family"])
        form_static.addRow(self.chk_static_show)
        form_static.addRow("Texte:", self.static_text_input)
        form_static.addRow("Centre X:", self.static_cx)
        form_static.addRow("Position Y:", self.static_y)
        form_static.addRow("Taille Police:", self.static_font)
        form_static.addRow("Type Police:", self.static_font_family)
        v_elements.addLayout(form_static)
        v_elements.addWidget(QLabel("<hr>"))

        # -- Product Name --
        e_name = self.cfg["elements"]["product_name"]
        form_name = QFormLayout()
        self.chk_name_show = QCheckBox("Afficher le nom du produit")
        self.chk_name_show.setChecked(e_name["show"])
        self.name_cx = self._create_double_spinbox(e_name["center_x_mm"])
        self.name_y = self._create_double_spinbox(e_name["y_pos_mm"])
        self.name_font = self._create_spinbox(e_name["font_size"], 1, 50)
        self.name_font_family = self._create_font_combobox(e_name.get("font_family", "arial.ttf"))
        form_name.addRow(self.chk_name_show)
        form_name.addRow("Centre X:", self.name_cx)
        form_name.addRow("Position Y:", self.name_y)
        form_name.addRow("Taille Police:", self.name_font)
        form_name.addRow("Type Police:", self.name_font_family)
        v_elements.addLayout(form_name)
        v_elements.addWidget(QLabel("<hr>")) 

        # -- Category (Catégorie) --
        e_cat = self.cfg["elements"].get("category", {"show": False, "center_x_mm": 10, "y_pos_mm": 9, "font_size": 10, "font_family": "arial.ttf"})
        form_cat = QFormLayout()
        self.chk_category_show = QCheckBox("Afficher la catégorie")
        self.chk_category_show.setChecked(e_cat["show"])
        self.category_cx = self._create_double_spinbox(e_cat["center_x_mm"])
        self.category_y = self._create_double_spinbox(e_cat["y_pos_mm"])
        self.category_font = self._create_spinbox(e_cat["font_size"], 1, 50)
        self.category_font_family = self._create_font_combobox(e_cat.get("font_family", "arial.ttf"))
        form_cat.addRow(self.chk_category_show)
        form_cat.addRow("Centre X:", self.category_cx)
        form_cat.addRow("Position Y:", self.category_y)
        form_cat.addRow("Taille Police:", self.category_font)
        form_cat.addRow("Type Police:", self.category_font_family)
        v_elements.addLayout(form_cat)
        v_elements.addWidget(QLabel("<hr>"))

        # -- Model Name --
        e_model = self.cfg["elements"]["model_name"]
        form_model = QFormLayout()
        self.chk_model_show = QCheckBox("Afficher le modèle")
        self.chk_model_show.setChecked(e_model["show"])
        self.model_cx = self._create_double_spinbox(e_model["center_x_mm"])
        self.model_y = self._create_double_spinbox(e_model["y_pos_mm"])
        self.model_font = self._create_spinbox(e_model["font_size"], 1, 50)
        self.model_font_family = self._create_font_combobox(e_model["font_family"])
        form_model.addRow(self.chk_model_show)
        form_model.addRow("Centre X:", self.model_cx)
        form_model.addRow("Position Y:", self.model_y)
        form_model.addRow("Taille Police:", self.model_font)
        form_model.addRow("Type Police:", self.model_font_family)
        v_elements.addLayout(form_model)
        v_elements.addWidget(QLabel("<hr>"))

        # -- Metal Type --
        e_metal = self.cfg["elements"]["metal_type"]
        form_metal = QFormLayout()
        self.chk_metal_show = QCheckBox("Afficher le type de métal")
        self.chk_metal_show.setChecked(e_metal["show"])
        self.metal_cx = self._create_double_spinbox(e_metal["center_x_mm"])
        self.metal_y = self._create_double_spinbox(e_metal["y_pos_mm"])
        self.metal_font = self._create_spinbox(e_metal["font_size"], 1, 50)
        self.metal_font_family = self._create_font_combobox(e_metal["font_family"])
        form_metal.addRow(self.chk_metal_show)
        form_metal.addRow("Centre X:", self.metal_cx)
        form_metal.addRow("Position Y:", self.metal_y)
        form_metal.addRow("Taille Police:", self.metal_font)
        form_metal.addRow("Type Police:", self.metal_font_family)
        v_elements.addLayout(form_metal)
        v_elements.addWidget(QLabel("<hr>"))

        # -- Price --
        e_price = self.cfg["elements"]["price"]
        form_price = QFormLayout()
        self.chk_price_show = QCheckBox("Afficher le prix")
        self.chk_price_show.setChecked(e_price["show"])
        self.price_cx = self._create_double_spinbox(e_price["center_x_mm"])
        self.price_y = self._create_double_spinbox(e_price["y_pos_mm"])
        self.price_font = self._create_spinbox(e_price["font_size"], 1, 50)
        self.price_font_family = self._create_font_combobox(e_price.get("font_family", "arial.ttf"))
        form_price.addRow(self.chk_price_show)
        form_price.addRow("Centre X:", self.price_cx)
        form_price.addRow("Position Y:", self.price_y)
        form_price.addRow("Taille Police:", self.price_font)
        form_price.addRow("Type Police:", self.price_font_family)
        v_elements.addLayout(form_price)
        v_elements.addWidget(QLabel("<hr>"))

        # -- Barcode Lines --
        e_bc = self.cfg["elements"]["barcode"]
        form_bc = QFormLayout()
        self.chk_bc_show = QCheckBox("Afficher les lignes du code-barres")
        self.chk_bc_show.setChecked(e_bc["show"])
        self.bc_cx = self._create_double_spinbox(e_bc["center_x_mm"])
        self.bc_y = self._create_double_spinbox(e_bc["y_pos_mm"])
        self.bc_w = self._create_double_spinbox(e_bc["module_width_mm"], 0.01, 2.0, 0.01, 3)
        self.bc_h = self._create_double_spinbox(e_bc["height_mm"])
        form_bc.addRow(self.chk_bc_show)
        form_bc.addRow("Centre X (Lignes):", self.bc_cx)
        form_bc.addRow("Position Y (Lignes):", self.bc_y)
        form_bc.addRow("Largeur Module:", self.bc_w)
        form_bc.addRow("Hauteur Code:", self.bc_h)
        v_elements.addLayout(form_bc)
        v_elements.addWidget(QLabel("<hr>"))

        # -- Barcode Text (Numbers) -- 🆕 New Section
        e_bc_text = self.cfg["elements"]["barcode_text"]
        form_bc_text = QFormLayout()
        self.chk_bc_text_show = QCheckBox("Afficher le texte du code-barres (Numéros)")
        self.chk_bc_text_show.setChecked(e_bc_text["show"])
        self.bc_text_cx = self._create_double_spinbox(e_bc_text["center_x_mm"])
        self.bc_text_y = self._create_double_spinbox(e_bc_text["y_pos_mm"])
        self.bc_text_font = self._create_spinbox(e_bc_text["font_size"], 1, 50)
        self.bc_text_font_family = self._create_font_combobox(e_bc_text["font_family"])
        form_bc_text.addRow(self.chk_bc_text_show)
        form_bc_text.addRow("Centre X (Texte):", self.bc_text_cx)
        form_bc_text.addRow("Position Y (Texte):", self.bc_text_y)
        form_bc_text.addRow("Taille Police:", self.bc_text_font)
        form_bc_text.addRow("Type Police:", self.bc_text_font_family)
        v_elements.addLayout(form_bc_text)

        v_elements.addWidget(QLabel("<hr>"))

        # -- Weight (Poids) --
        e_weight = self.cfg["elements"]["weight"]
        form_weight = QFormLayout()
        self.chk_weight_show = QCheckBox("Afficher le poids (Weight)")
        self.chk_weight_show.setChecked(e_weight["show"])
        self.weight_cx = self._create_double_spinbox(e_weight["center_x_mm"])
        self.weight_y = self._create_double_spinbox(e_weight["y_pos_mm"])
        self.weight_font = self._create_spinbox(e_weight["font_size"], 1, 50)
        self.weight_font_family = self._create_font_combobox(e_weight.get("font_family", "arial.ttf"))
        self.weight_prefix = QLineEdit(e_weight.get("prefix", "Poids: "))
        self.weight_suffix = QLineEdit(e_weight.get("suffix", " g"))
        self.weight_decimals = self._create_spinbox(e_weight.get("decimals", 2), 0, 5)
        form_weight.addRow(self.chk_weight_show)
        form_weight.addRow("Centre X:", self.weight_cx)
        form_weight.addRow("Position Y:", self.weight_y)
        form_weight.addRow("Taille Police:", self.weight_font)
        form_weight.addRow("Type Police:", self.weight_font_family)
        form_weight.addRow("Préfixe:", self.weight_prefix)
        form_weight.addRow("Suffixe:", self.weight_suffix)
        form_weight.addRow("Décimales:", self.weight_decimals)
        v_elements.addLayout(form_weight)

        layout.addWidget(grp_elements)
        layout.addStretch()
        
        scroll.setWidget(scroll_content)
        left_layout.addWidget(scroll)

        # === Action Buttons ===
        btn_layout = QHBoxLayout()
        
        btn_save = QPushButton("💾 Enregistrer")
        btn_save.setMinimumHeight(35)
        btn_save.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold; border-radius: 4px;")
        btn_save.setCursor(Qt.PointingHandCursor)
        btn_save.clicked.connect(self.save_callback)
        
        btn_test = QPushButton("🖨️ Imprimer un Test")
        btn_test.setMinimumHeight(35)
        btn_test.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold; border-radius: 4px;")
        btn_test.setCursor(Qt.PointingHandCursor)
        btn_test.clicked.connect(self.print_test_label)
        
        btn_layout.addWidget(btn_save)
        btn_layout.addWidget(btn_test)
        left_layout.addLayout(btn_layout)

        # ==========================================
        # Right Panel: Live Preview
        # ==========================================
        right_panel = QGroupBox("👁️ Aperçu en direct")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setAlignment(Qt.AlignCenter)
        
        self.lbl_preview = QLabel("Chargement de l'aperçu...")
        self.lbl_preview.setAlignment(Qt.AlignCenter)
        self.lbl_preview.setStyleSheet("background-color: #ffffff; border: 2px dashed #bdc3c7; border-radius: 8px; padding: 20px;")
        
        hint = QLabel("💡 1 carreau = 1 mm | Ligne bleue = 5 mm | Ligne rouge = 10 mm")
        hint.setStyleSheet("color: #7f8c8d; font-weight: bold; font-size: 11px;")
        hint.setAlignment(Qt.AlignCenter)

        right_layout.addStretch()
        right_layout.addWidget(self.lbl_preview)
        right_layout.addWidget(hint)
        right_layout.addStretch()

        main_layout.addWidget(left_panel, 1) 
        main_layout.addWidget(right_panel, 1) 

    def connect_signals_for_preview(self):
        for widget in self.findChildren(QDoubleSpinBox) + self.findChildren(QSpinBox):
            widget.valueChanged.connect(self.trigger_preview)
        for widget in self.findChildren(QCheckBox):
            widget.stateChanged.connect(self.trigger_preview)
        for widget in self.findChildren(QComboBox):
            widget.currentTextChanged.connect(self.trigger_preview)
        self.static_text_input.textChanged.connect(self.trigger_preview)
        self.weight_prefix.textChanged.connect(self.trigger_preview)
        self.weight_suffix.textChanged.connect(self.trigger_preview)

    def trigger_preview(self, *args):
        self.preview_timer.start()

    # ==========================================
    # 🎨 Label Image Generation
    # ==========================================
    def get_current_label_image(self):
        w_mm = self.lbl_w.value()
        h_mm = self.lbl_h.value()
        if w_mm <= 0 or h_mm <= 0: return None

        W_raw = int(w_mm * self.DPI_MULTIPLIER)
        W = (W_raw + 7) // 8 * 8  
        H = int(h_mm * self.DPI_MULTIPLIER)
        
        img = Image.new('L', (W, H), 255)
        draw = ImageDraw.Draw(img)
        
        def get_font(font_name, size):
            if size <= 0: return None
            try: return ImageFont.truetype(font_name, size)
            except: return ImageFont.load_default()

        # 1. Static Text
        if self.chk_static_show.isChecked() and self.static_font.value() > 0:
            font = get_font(self.static_font_family.currentText(), self.static_font.value())
            nx = int(self.static_cx.value() * self.DPI_MULTIPLIER)
            ny = int(self.static_y.value() * self.DPI_MULTIPLIER)
            text = self.static_text_input.text()
            bbox = draw.textbbox((0, 0), text, font=font)
            draw.text((nx - (bbox[2]-bbox[0])//2, ny), text, fill=0, font=font)

        # 2. Product Name
        if self.chk_name_show.isChecked() and self.name_font.value() > 0:
            font = get_font(self.name_font_family.currentText(), self.name_font.value())
            nx = int(self.name_cx.value() * self.DPI_MULTIPLIER)
            ny = int(self.name_y.value() * self.DPI_MULTIPLIER)
            text = "Bijou Test"
            bbox = draw.textbbox((0, 0), text, font=font)
            draw.text((nx - (bbox[2]-bbox[0])//2, ny), text, fill=0, font=font)

        # 2.5 Category (Catégorie)
        if hasattr(self, 'chk_category_show') and self.chk_category_show.isChecked() and self.category_font.value() > 0:
            font = get_font(self.category_font_family.currentText(), self.category_font.value())
            nx = int(self.category_cx.value() * self.DPI_MULTIPLIER)
            ny = int(self.category_y.value() * self.DPI_MULTIPLIER)
            text = "Collier" # 🟢 اسم صنف تجريبي للمعاينة
            bbox = draw.textbbox((0, 0), text, font=font)
            draw.text((nx - (bbox[2]-bbox[0])//2, ny), text, fill=0, font=font)

        # 3. Model Name
        if self.chk_model_show.isChecked() and self.model_font.value() > 0:
            font = get_font(self.model_font_family.currentText(), self.model_font.value())
            nx = int(self.model_cx.value() * self.DPI_MULTIPLIER)
            ny = int(self.model_y.value() * self.DPI_MULTIPLIER)
            text = "Bague"
            bbox = draw.textbbox((0, 0), text, font=font)
            draw.text((nx - (bbox[2]-bbox[0])//2, ny), text, fill=0, font=font)

        # 4. Metal Type
        if self.chk_metal_show.isChecked() and self.metal_font.value() > 0:
            font = get_font(self.metal_font_family.currentText(), self.metal_font.value())
            nx = int(self.metal_cx.value() * self.DPI_MULTIPLIER)
            ny = int(self.metal_y.value() * self.DPI_MULTIPLIER)
            text = "Or 18K"
            bbox = draw.textbbox((0, 0), text, font=font)
            draw.text((nx - (bbox[2]-bbox[0])//2, ny), text, fill=0, font=font)

        # 5. Price
        if self.chk_price_show.isChecked() and self.price_font.value() > 0:
            font = get_font(self.price_font_family.currentText(), self.price_font.value())
            px = int(self.price_cx.value() * self.DPI_MULTIPLIER)
            py = int(self.price_y.value() * self.DPI_MULTIPLIER)
            text = "15000 DA"
            bbox = draw.textbbox((0, 0), text, font=font)
            draw.text((px - (bbox[2]-bbox[0])//2, py), text, fill=0, font=font)

        # 6. Barcode Lines
        barcode_value = "123123123123"
        if self.chk_bc_show.isChecked():
            try:
                writer = ImageWriter(format="PNG")
                bc_class = barcode.get_barcode_class('code128')
                opts = {
                    "module_width": max(0.05, self.bc_w.value()), 
                    "module_height": max(1, self.bc_h.value()),
                    "background": "white", "foreground": "black", 
                    "write_text": False, # ⬅️ Disabled text here
                    "quiet_zone": 0.0
                }
                fp = io.BytesIO()
                bc_class(barcode_value, writer=writer).write(fp, options=opts)
                fp.seek(0)
                
                bc_img = Image.open(fp).convert("L")
                inv = ImageOps.invert(bc_img) 
                bbox = inv.getbbox()
                if bbox: bc_img = bc_img.crop(bbox)
                
                bc_cx = int(self.bc_cx.value() * self.DPI_MULTIPLIER)
                bc_y = int(self.bc_y.value() * self.DPI_MULTIPLIER)
                
                img.paste(bc_img, (bc_cx - bc_img.width//2, bc_y))
            except Exception as e:
                print("Barcode Error:", e)

        # 7. Barcode Text (Independent Element) - Using exact same logic as Price/Name
        if self.chk_bc_text_show.isChecked() and self.bc_text_font.value() > 0:
            font = get_font(self.bc_text_font_family.currentText(), self.bc_text_font.value())
            nx = int(self.bc_text_cx.value() * self.DPI_MULTIPLIER)
            ny = int(self.bc_text_y.value() * self.DPI_MULTIPLIER)
            text = "123123123123" # Text to display
            
            # Bounding box and centering logic identical to other text elements
            bbox = draw.textbbox((0, 0), text, font=font)
            draw.text((nx - (bbox[2] - bbox[0]) // 2, ny), text, fill=0, font=font)

        # 8. Weight (Poids)
        if self.chk_weight_show.isChecked() and self.weight_font.value() > 0:
            font = get_font(self.weight_font_family.currentText(), self.weight_font.value())
            nx = int(self.weight_cx.value() * self.DPI_MULTIPLIER)
            ny = int(self.weight_y.value() * self.DPI_MULTIPLIER)
            decimals = self.weight_decimals.value()
            sample_weight = round(3.75, decimals)
            text = f"{self.weight_prefix.text()}{sample_weight:.{decimals}f}{self.weight_suffix.text()}"
            bbox = draw.textbbox((0, 0), text, font=font)
            draw.text((nx - (bbox[2] - bbox[0]) // 2, ny), text, fill=0, font=font)

        return img.point(lambda x: 0 if x < 128 else 255).convert('1', dither=Image.NONE)

    # ==========================================
    # 👁️ Draw Preview Grid
    # ==========================================
    def generate_preview(self):
        label_bw = self.get_current_label_image()
        if not label_bw: return

        w_mm = self.lbl_w.value()
        h_mm = self.lbl_h.value()
        W, H = label_bw.size

        grid_img = Image.new('RGB', (W, H), 'white')
        draw = ImageDraw.Draw(grid_img)
        
        for i in range(0, int(w_mm) + 1):
            x = int(i * self.DPI_MULTIPLIER)
            if i % 10 == 0:
                draw.line([(x, 0), (x, H)], fill="#ffcccc", width=2) 
                if i > 0: draw.text((x + 2, 2), str(i), fill="#ff5555")
            elif i % 5 == 0: draw.line([(x, 0), (x, H)], fill="#cceeff", width=1)
            else: draw.line([(x, 0), (x, H)], fill="#f0f0f0", width=1)

        for i in range(0, int(h_mm) + 1):
            y = int(i * self.DPI_MULTIPLIER)
            if i % 10 == 0:
                draw.line([(0, y), (W, y)], fill="#ffcccc", width=2)
                if i > 0: draw.text((2, y + 2), str(i), fill="#ff5555")
            elif i % 5 == 0: draw.line([(0, y), (W, y)], fill="#cceeff", width=1)
            else: draw.line([(0, y), (W, y)], fill="#f0f0f0", width=1)

        mask = ImageOps.invert(label_bw.convert("L"))
        black_layer = Image.new("RGB", label_bw.size, "black")
        grid_img.paste(black_layer, (0, 0), mask)
        
        data = grid_img.tobytes("raw", "RGB")
        qim = QImage(data, grid_img.width, grid_img.height, grid_img.width * 3, QImage.Format_RGB888)
        pix = QPixmap.fromImage(qim)
        scaled_pix = pix.scaled(grid_img.width * 2, grid_img.height * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.lbl_preview.setPixmap(scaled_pix)

    def print_test_label(self):
        printer_name = self.cmb_label_printer.currentText()
        if not printer_name:
            QMessageBox.warning(self, "Erreur", "Veuillez d'abord sélectionner une imprimante.")
            return

        img = self.get_current_label_image()
        if not img: return

        # === 💡 التعديل الحاسم: تنسيق الأرقام لإزالة الفواصل الصفرية (مثال: 40.0 تصبح 40) ===
        # هذا يمنع خطأ TSPL Syntax Error الذي يسبب خروج الورقة بيضاء
        w_mm = f"{self.lbl_w.value():g}"
        h_mm = f"{self.lbl_h.value():g}"
        gap = f"{self.lbl_gap.value():g}"
        
        shift_x_dots = int(self.off_x.value() * self.DPI_MULTIPLIER)
        shift_y_dots = int(self.off_y.value() * self.DPI_MULTIPLIER)
        
        W, H = img.size
        print_canvas = Image.new('1', (W, H), 255) 
        print_canvas.paste(img, (shift_x_dots, shift_y_dots))
        
        Wb = W // 8  
        cmds = [
            f"SIZE {w_mm} mm, {h_mm} mm",
            f"GAP {gap} mm, 0 mm",
            "DIRECTION 1", "CLS",
            "SET PEEL OFF", "SET TEAR ON",   
            f"BITMAP 0,0,{Wb},{H},0," 
        ]
        
        # دمج الأوامر وتحويلها للطباعة بنفس الطريقة الدقيقة المستخدمة في inventory_view.py
        data = print_canvas.tobytes()
        tspl = "\r\n".join(cmds).encode("ascii") + data + b"\r\nPRINT 1\r\n"
        
        try:
            hprinter = win32print.OpenPrinter(printer_name)
            try:
                win32print.StartDocPrinter(hprinter, 1, ("Test Label", None, "RAW"))
                win32print.StartPagePrinter(hprinter)
                win32print.WritePrinter(hprinter, tspl)
                win32print.EndPagePrinter(hprinter)
                win32print.EndDocPrinter(hprinter)
            finally:
                win32print.ClosePrinter(hprinter)
                
            QMessageBox.information(self, "Succès", "Impression de test envoyée à l'imprimante !")
        except Exception as e:
            QMessageBox.critical(self, "Erreur", f"Échec de l'impression :\n{str(e)}")

    def update_config_dict(self):
        self.cfg["printer_name"] = self.cmb_label_printer.currentText()
        self.cfg["label"]["width_mm"] = self.lbl_w.value()
        self.cfg["label"]["height_mm"] = self.lbl_h.value()
        self.cfg["label"]["gap_mm"] = self.lbl_gap.value()
        
        self.cfg["print_area"]["x_pos_mm"] = self.off_x.value()
        self.cfg["print_area"]["y_pos_mm"] = self.off_y.value()
        
        # Static Text
        self.cfg["elements"]["static_text"]["show"] = self.chk_static_show.isChecked()
        self.cfg["elements"]["static_text"]["text"] = self.static_text_input.text()
        self.cfg["elements"]["static_text"]["center_x_mm"] = self.static_cx.value()
        self.cfg["elements"]["static_text"]["y_pos_mm"] = self.static_y.value()
        self.cfg["elements"]["static_text"]["font_size"] = self.static_font.value()
        self.cfg["elements"]["static_text"]["font_family"] = self.static_font_family.currentText()

        # Product Name
        self.cfg["elements"]["product_name"]["show"] = self.chk_name_show.isChecked()
        self.cfg["elements"]["product_name"]["center_x_mm"] = self.name_cx.value()
        self.cfg["elements"]["product_name"]["y_pos_mm"] = self.name_y.value()
        self.cfg["elements"]["product_name"]["font_size"] = self.name_font.value()
        self.cfg["elements"]["product_name"]["font_family"] = self.name_font_family.currentText()

        # Category
        if "category" not in self.cfg["elements"]:
            self.cfg["elements"]["category"] = {}
        self.cfg["elements"]["category"]["show"] = self.chk_category_show.isChecked()
        self.cfg["elements"]["category"]["center_x_mm"] = self.category_cx.value()
        self.cfg["elements"]["category"]["y_pos_mm"] = self.category_y.value()
        self.cfg["elements"]["category"]["font_size"] = self.category_font.value()
        self.cfg["elements"]["category"]["font_family"] = self.category_font_family.currentText()
        
        # Model Name
        self.cfg["elements"]["model_name"]["show"] = self.chk_model_show.isChecked()
        self.cfg["elements"]["model_name"]["center_x_mm"] = self.model_cx.value()
        self.cfg["elements"]["model_name"]["y_pos_mm"] = self.model_y.value()
        self.cfg["elements"]["model_name"]["font_size"] = self.model_font.value()
        self.cfg["elements"]["model_name"]["font_family"] = self.model_font_family.currentText()

        # Metal Type
        self.cfg["elements"]["metal_type"]["show"] = self.chk_metal_show.isChecked()
        self.cfg["elements"]["metal_type"]["center_x_mm"] = self.metal_cx.value()
        self.cfg["elements"]["metal_type"]["y_pos_mm"] = self.metal_y.value()
        self.cfg["elements"]["metal_type"]["font_size"] = self.metal_font.value()
        self.cfg["elements"]["metal_type"]["font_family"] = self.metal_font_family.currentText()

        # Price
        self.cfg["elements"]["price"]["show"] = self.chk_price_show.isChecked()
        self.cfg["elements"]["price"]["center_x_mm"] = self.price_cx.value()
        self.cfg["elements"]["price"]["y_pos_mm"] = self.price_y.value()
        self.cfg["elements"]["price"]["font_size"] = self.price_font.value()
        self.cfg["elements"]["price"]["font_family"] = self.price_font_family.currentText()

        # Barcode Lines
        self.cfg["elements"]["barcode"]["show"] = self.chk_bc_show.isChecked()
        self.cfg["elements"]["barcode"]["center_x_mm"] = self.bc_cx.value()
        self.cfg["elements"]["barcode"]["y_pos_mm"] = self.bc_y.value()
        self.cfg["elements"]["barcode"]["module_width_mm"] = self.bc_w.value()
        self.cfg["elements"]["barcode"]["height_mm"] = self.bc_h.value()

        # Barcode Text (Independent)
        self.cfg["elements"]["barcode_text"]["show"] = self.chk_bc_text_show.isChecked()
        self.cfg["elements"]["barcode_text"]["center_x_mm"] = self.bc_text_cx.value()
        self.cfg["elements"]["barcode_text"]["y_pos_mm"] = self.bc_text_y.value()
        self.cfg["elements"]["barcode_text"]["font_size"] = self.bc_text_font.value()
        self.cfg["elements"]["barcode_text"]["font_family"] = self.bc_text_font_family.currentText()

        # Weight (Poids)
        self.cfg["elements"]["weight"]["show"] = self.chk_weight_show.isChecked()
        self.cfg["elements"]["weight"]["center_x_mm"] = self.weight_cx.value()
        self.cfg["elements"]["weight"]["y_pos_mm"] = self.weight_y.value()
        self.cfg["elements"]["weight"]["font_size"] = self.weight_font.value()
        self.cfg["elements"]["weight"]["font_family"] = self.weight_font_family.currentText()
        self.cfg["elements"]["weight"]["prefix"] = self.weight_prefix.text()
        self.cfg["elements"]["weight"]["suffix"] = self.weight_suffix.text()
        self.cfg["elements"]["weight"]["decimals"] = self.weight_decimals.value()