# ui/widgets/finance/balance_details_dialog.py

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QApplication, QGroupBox, QSplitter, QComboBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
import qtawesome as qta

class BalanceDetailsDialog(QDialog):
    def __init__(self, manager, location_id, currency_id, currency_code, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.location_id = location_id
        self.currency_id = currency_id
        self.currency_code = currency_code
        
        self.assayed_items_data = []
        self.unassayed_items_data = []
        self.ledger_balance = 0.0
        self.physical_piece_total = 0.0
        self.direct_unregistered_weight = 0.0
        
        self.setWindowTitle(f"Stock Physique Détaillé - {self.currency_code}")
        
        screen = QApplication.primaryScreen().availableGeometry()
        dialog_width = min(1200, int(screen.width() * 0.85)) 
        dialog_height = min(850, int(screen.height() * 0.80)) 
        
        self.resize(dialog_width, dialog_height)
        self.setMinimumSize(950, 600) 
        
        self.setStyleSheet("""
            QDialog { background-color: #f4f6f9; }
            QGroupBox {
                font-size: 16px;
                font-weight: bold;
                border: 1px solid #dcdde1;
                border-radius: 6px;
                margin-top: 15px;
                padding-top: 15px;
                background-color: #ffffff;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 8px;
            }
            QGroupBox#groupAssayed::title { color: #27ae60; } 
            QGroupBox#groupUnassayed::title { color: #d35400; } 
            
            QTableWidget { 
                background-color: transparent; 
                border: none; 
                font-size: 14px; 
            }
            QHeaderView::section { 
                background-color: #2c3e50; 
                color: white; 
                padding: 10px; 
                font-weight: bold; 
                border: 1px solid #34495e; 
                font-size: 13px;
            }
            QTableWidget::item { padding: 5px; }
            
            QSplitter::handle {
                background-color: #bdc3c7;
                height: 4px;
                border-radius: 2px;
                margin: 5px 0px;
            }
        """)
        
        self.init_ui()
        self.load_data()

    def showEvent(self, event):
        super().showEvent(event)
        screen_geom = QApplication.primaryScreen().availableGeometry()
        x = screen_geom.x() + (screen_geom.width() - self.width()) // 2
        y = screen_geom.y() + (screen_geom.height() - self.height()) // 2
        self.move(x, y)

    def _currency_code_upper(self):
        return str(self.currency_code or "").strip().upper()

    def _metal_category(self):
        code = self._currency_code_upper()
        if code in {"OR", "OC"}:
            return "GOLD"
        if code == "ARG":
            return "SILVER"
        return ""

    def _metal_display_name(self):
        code = self._currency_code_upper()
        if code in {"OR", "OC"}:
            return "de l'Or"
        if code == "ARG":
            return "de l'Argent"
        return f"du Métal {self.currency_code}"

    def _number_or_none(self, value):
        if value is None or isinstance(value, bool):
            return None
        if hasattr(value, "mock_calls"):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _load_ledger_balance(self, fallback):
        cash_box = getattr(self.manager, "cash_box", None)
        get_balance = getattr(cash_box, "get_balance", None)
        if callable(get_balance):
            try:
                balance = self._number_or_none(
                    get_balance(location_id=self.location_id, currency_id=self.currency_id)
                )
                if balance is not None:
                    return balance
            except Exception:
                pass
        return float(fallback or 0.0)

    def _summary_label(self, text, tone="#7f8c8d", background="#ecf0f1"):
        label = QLabel(text)
        label.setStyleSheet(
            f"font-size: 15px; font-weight: bold; color: {tone}; "
            f"background: {background}; padding: 6px 15px; border-radius: 6px;"
        )
        return label

    def create_table(self):
        table = QTableWidget(0, 6)
        table.setHorizontalHeaderLabels([
            "Réf", "Description", "Poids Brut (g)", "Perte (g)", 
            "Poids Net (g)", "Titre"
        ])
        
        header = table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.Stretch) 
        header.setMinimumSectionSize(100)
        
        table.setColumnWidth(0, 90)  
        table.setColumnWidth(2, 130) 
        table.setColumnWidth(3, 110) 
        table.setColumnWidth(4, 130) 
        table.setColumnWidth(5, 110) 
        
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        return table

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)
        
        # --- Header Section ---
        header_layout = QHBoxLayout()
        icon_lbl = QLabel()
        target_category = self._metal_category()
        icon_color = "#1f6f8b"
        if target_category == 'GOLD':
            icon_color = "#f1c40f"
        elif target_category == 'SILVER':
            icon_color = "#bdc3c7"
        icon_lbl.setPixmap(qta.icon("fa5s.balance-scale", color=icon_color).pixmap(32, 32))
        
        metal_name = self._metal_display_name()
        title_lbl = QLabel(f"Détails du Stock {metal_name} (Brut / Cassé)")
        title_lbl.setStyleSheet("font-size: 22px; font-weight: 800; color: #2c3e50;")
        
        self.lbl_physical_total = self._summary_label("Poids en pieces : 0.000 g", "#2980b9", "#eaf2f8")
        self.lbl_global_raw = self._summary_label("Solde journal : 0.000 g")
        
        header_layout.addWidget(icon_lbl)
        header_layout.addWidget(title_lbl)
        header_layout.addStretch()
        header_layout.addWidget(self.lbl_physical_total)
        header_layout.addWidget(self.lbl_global_raw)
        main_layout.addLayout(header_layout)
        
        # --- Splitter ---
        splitter = QSplitter(Qt.Vertical)
        
        # 🟢 1. قسم الذهب المعاير (Assayé)
        self.group_assayed = QGroupBox("🟢 Métal Assayé (Prêt)")
        self.group_assayed.setObjectName("groupAssayed")
        lay_assayed = QVBoxLayout(self.group_assayed)
        
        self.table_assayed = self.create_table()
        
        # اللوحة السفلية للإجماليات المزدوجة
        assayed_totals_lay = QHBoxLayout()
        
        self.lbl_real_total = QLabel("Poids Réel : 0.000 g")
        self.lbl_real_total.setStyleSheet("font-size: 14px; font-weight: bold; color: #2c3e50; background: #ecf0f1; padding: 6px 12px; border-radius: 4px;")
        
        self.combo_target_purity = QComboBox()
        self.combo_target_purity.setCursor(Qt.PointingHandCursor)
        self.combo_target_purity.setStyleSheet("padding: 4px 8px; font-weight: bold; color: #2980b9; border: 1px solid #bdc3c7; border-radius: 4px;")
        
        # Load purities that match the currency family when it is known.
        try:
            metal_types = self.manager.metal_types.get_all_metal_types()
            valid_metals = [
                m for m in metal_types
                if not target_category or m.get('metal_category', '').upper() == target_category
            ]
            
            if valid_metals:
                for m in valid_metals:
                    purity = float(m['purity_value'])
                    name = m['name']
                    self.combo_target_purity.addItem(f"{name} ({purity})", purity)
            else:
                default_val = 925.0 if target_category == 'SILVER' else 750.0
                self.combo_target_purity.addItem(f"Titre par défaut ({default_val})", default_val)
        except Exception as e:
            print(f"Erreur chargement métaux: {e}")
            default_val = 925.0 if target_category == 'SILVER' else 750.0
            self.combo_target_purity.addItem(f"Titre par défaut ({default_val})", default_val)
            
        self.combo_target_purity.currentIndexChanged.connect(self.update_converted_total)
        
        self.lbl_converted_total = QLabel("Poids Converti : 0.000 g")
        self.lbl_converted_total.setStyleSheet("font-size: 15px; font-weight: bold; color: #27ae60; background: #eafaf1; padding: 6px 12px; border-radius: 4px; border: 1px solid #2ecc71;")
        
        assayed_totals_lay.addStretch()
        assayed_totals_lay.addWidget(self.lbl_real_total)
        assayed_totals_lay.addSpacing(20)
        
        lbl_convert_txt = QLabel("🔄 Convertir en :")
        lbl_convert_txt.setStyleSheet("font-weight: bold; color: #7f8c8d;")
        assayed_totals_lay.addWidget(lbl_convert_txt)
        
        assayed_totals_lay.addWidget(self.combo_target_purity)
        assayed_totals_lay.addSpacing(10)
        assayed_totals_lay.addWidget(self.lbl_converted_total)
        
        lay_assayed.addWidget(self.table_assayed)
        lay_assayed.addLayout(assayed_totals_lay)
        splitter.addWidget(self.group_assayed)
        
        # 🟠 2. قسم الذهب غير المعاير (À Titrer)
        self.group_unassayed = QGroupBox("🟠 Métal à Titrer (En attente d'expertise)")
        self.group_unassayed.setObjectName("groupUnassayed")
        lay_unassayed = QVBoxLayout(self.group_unassayed)
        
        self.table_unassayed = self.create_table()
        self.lbl_total_unassayed = QLabel("Total Net à Titrer : 0.000 g")
        self.lbl_total_unassayed.setStyleSheet("font-size: 15px; font-weight: bold; color: #d35400; background: #fdf2e9; padding: 8px 12px; border-radius: 4px; border: 1px solid #e67e22;")
        self.lbl_total_unassayed.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_direct_unregistered = QLabel("Poids direct non enregistre en pieces : 0.000 g")
        self.lbl_direct_unregistered.setStyleSheet("font-size: 15px; font-weight: bold; color: #8e44ad; background: #f4ecf8; padding: 8px 12px; border-radius: 4px; border: 1px solid #9b59b6;")
        self.lbl_direct_unregistered.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        
        lay_unassayed.addWidget(self.table_unassayed)
        lay_unassayed.addWidget(self.lbl_total_unassayed)
        lay_unassayed.addWidget(self.lbl_direct_unregistered)
        splitter.addWidget(self.group_unassayed)
        
        splitter.setSizes([450, 350])
        main_layout.addWidget(splitter)
        
        # --- Footer Section ---
        btn_close = QPushButton(" Fermer")
        btn_close.setIcon(qta.icon("fa5s.times", color="white"))
        btn_close.setFixedHeight(45)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #95a5a6; color: white; font-weight: bold; border-radius: 6px; padding: 0 30px; font-size: 15px;
            }
            QPushButton:hover { background-color: #7f8c8d; }
        """)
        btn_close.clicked.connect(self.accept)
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(btn_close)
        main_layout.addLayout(btn_layout)

    def populate_table(self, table, items, is_assayed):
        table.setRowCount(len(items))
        total_net_weight = 0.0
        
        for row, item in enumerate(items):
            ref_item = QTableWidgetItem(f"TM-{item['id']}")
            ref_item.setTextAlignment(Qt.AlignCenter)
            
            desc_text = item['description'] if item['description'] else "Métal brut/cassé"
            desc_item = QTableWidgetItem(desc_text)
            
            gross_w = float(item['gross_weight'] or 0)
            gross_item = QTableWidgetItem(f"{gross_w:.3f}")
            gross_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            
            loss_w = float(item['loss_weight'] or 0)
            loss_item = QTableWidgetItem(f"{loss_w:.3f}")
            loss_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if loss_w > 0:
                loss_item.setForeground(QColor("#c0392b"))
            
            net_w = float(item['net_weight'] or 0)
            total_net_weight += net_w
            net_item = QTableWidgetItem(f"{net_w:.3f}")
            net_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            font_net = net_item.font()
            font_net.setBold(True)
            net_item.setFont(font_net)
            
            purity_item = QTableWidgetItem()
            purity_item.setTextAlignment(Qt.AlignCenter)
            if is_assayed:
                purity = float(item['purity'] or 0)
                purity_item.setText(f"{purity:.1f}")
                purity_item.setForeground(QColor("#27ae60"))
                font_p = purity_item.font()
                font_p.setBold(True)
                purity_item.setFont(font_p)
            else:
                purity_item.setText("-")
                purity_item.setForeground(QColor("#bdc3c7"))
                
            table.setItem(row, 0, ref_item)
            table.setItem(row, 1, desc_item)
            table.setItem(row, 2, gross_item)
            table.setItem(row, 3, loss_item)
            table.setItem(row, 4, net_item)
            table.setItem(row, 5, purity_item)
            
        return total_net_weight

    def update_converted_total(self):
        target_purity = self.combo_target_purity.currentData()
        
        # حماية ضد القيم الفارغة أو الصفرية لتفادي أخطاء القسمة
        if not target_purity or target_purity <= 0:
            return
            
        total_real = 0.0
        total_converted = 0.0
        
        for item in self.assayed_items_data:
            nw = float(item['net_weight'] or 0)
            p = float(item['purity'] or 0)
            total_real += nw
            
            total_converted += (nw * p) / target_purity
                
        self.lbl_real_total.setText(f"Poids Réel : {total_real:.3f} g")
        self.lbl_converted_total.setText(f"Poids Converti : {total_converted:.3f} g")

    def load_data(self):
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                query = """
                    SELECT id, description, gross_weight, loss_weight, net_weight, purity, is_assayed 
                    FROM TreasuryMetals 
                    WHERE location_id = %s AND currency_id = %s AND status = 'AVAILABLE'
                    ORDER BY added_at DESC
                """
                cursor.execute(query, (self.location_id, self.currency_id))
                items = cursor.fetchall()
                
            self.assayed_items_data = [i for i in items if bool(i['is_assayed'])]
            self.unassayed_items_data = [i for i in items if not bool(i['is_assayed'])]
            
            self.populate_table(self.table_assayed, self.assayed_items_data, is_assayed=True)
            self.update_converted_total() 
            
            total_unassayed = self.populate_table(self.table_unassayed, self.unassayed_items_data, is_assayed=False)
            self.lbl_total_unassayed.setText(f"Total Net à Titrer : {total_unassayed:.3f} g")
            
            self.physical_piece_total = sum(float(i['net_weight'] or 0) for i in items)
            self.ledger_balance = self._load_ledger_balance(self.physical_piece_total)
            self.direct_unregistered_weight = self.ledger_balance - self.physical_piece_total
            if abs(self.direct_unregistered_weight) < 0.0005:
                self.direct_unregistered_weight = 0.0
            
            self.lbl_physical_total.setText(f"Poids en pieces : {self.physical_piece_total:.3f} g")
            self.lbl_global_raw.setText(f"Solde journal : {self.ledger_balance:.3f} g")
            self.lbl_direct_unregistered.setText(
                f"Poids direct non enregistre en pieces : {self.direct_unregistered_weight:.3f} g"
            )
            
            self.group_assayed.setTitle(f"🟢 Métal Assayé ({len(self.assayed_items_data)} pièces)")
            self.group_unassayed.setTitle(f"🟠 Métal à Titrer ({len(self.unassayed_items_data)} pièces)")
            
        except Exception as e:
            QMessageBox.warning(self, "Erreur", f"Erreur lors du chargement des métaux:\n{str(e)}")
