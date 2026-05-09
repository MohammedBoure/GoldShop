# ui/tools/market_view.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, 
    QHeaderView, QPushButton, QLabel, QGroupBox, QMessageBox, QProgressBar,
    QSizePolicy, QFrame, QTabWidget, QScrollArea, QLineEdit
)
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QSize
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPalette
import qtawesome as qta
import datetime

# Graph Libraries
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from ui.deferred_loading import defer_initial_load

# --- Improved Thread ---
class AutoFetcherThread(QThread):
    finished = Signal(bool, str)
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
    def run(self):
        try:
            rates = self.manager.market.fetch_latest_rates_online()
            if rates:
                self.manager.market.save_rates_to_db(rates)
                self.finished.emit(True, "Success")
            else:
                self.finished.emit(False, "No data")
        except Exception as e:
            self.finished.emit(False, str(e))

# --- Professional Currency Card ---
class CurrencyCard(QFrame):
    def __init__(self, name, buy_price, sell_price, color_code, icon_name):
        super().__init__()
        self.setObjectName("CurrencyCard")
        self.setFixedWidth(280)
        self.setFixedHeight(140)
        
        # استايل عصري مع ظل خفيف وتدرج
        self.setStyleSheet(f"""
            #CurrencyCard {{
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ffffff, stop:1 #f8f9fa);
                border-radius: 15px;
                border: 1px solid #e0e6ed;
            }}
            #CurrencyCard:hover {{
                border: 2px solid {color_code};
                background-color: white;
            }}
        """)
        
        main_layout = QVBoxLayout(self)
        
        # Header (Icon + Name)
        header = QHBoxLayout()
        icon_lbl = QLabel()
        icon_lbl.setPixmap(qta.icon(icon_name, color=color_code).pixmap(32, 32))
        
        name_lbl = QLabel(name.upper())
        name_lbl.setStyleSheet(f"font-size: 15px; font-weight: 900; color: #34495e;")
        
        header.addWidget(icon_lbl)
        header.addWidget(name_lbl)
        header.addStretch()
        
        # Trend Label (Simulated trend for UI professionalism)
        trend_lbl = QLabel("LIVE")
        trend_lbl.setStyleSheet(f"background-color: {color_code}; color: white; border-radius: 5px; padding: 2px 8px; font-size: 10px; font-weight: bold;")
        header.addWidget(trend_lbl)
        
        main_layout.addLayout(header)
        main_layout.addSpacing(10)
        
        # Price Grid
        prices_layout = QHBoxLayout()
        
        buy_vbox = QVBoxLayout()
        buy_title = QLabel("ACHAT")
        buy_title.setStyleSheet("color: #7f8c8d; font-size: 11px; font-weight: bold;")
        buy_val = QLabel(f"{buy_price:,.2f}")
        buy_val.setStyleSheet(f"color: #27ae60; font-size: 18px; font-weight: 800;")
        buy_vbox.addWidget(buy_title)
        buy_vbox.addWidget(buy_val)
        
        sell_vbox = QVBoxLayout()
        sell_title = QLabel("VENTE")
        sell_title.setStyleSheet("color: #7f8c8d; font-size: 11px; font-weight: bold;")
        sell_val = QLabel(f"{sell_price:,.2f}")
        sell_val.setStyleSheet(f"color: #e74c3c; font-size: 18px; font-weight: 800;")
        sell_vbox.addWidget(sell_title)
        sell_vbox.addWidget(sell_val)
        
        prices_layout.addLayout(buy_vbox)
        prices_layout.addStretch()
        prices_layout.addLayout(sell_vbox)
        
        main_layout.addLayout(prices_layout)
        
        footer = QLabel("Dinars Algériens (DA)")
        footer.setStyleSheet("color: #95a5a6; font-size: 10px; font-style: italic;")
        main_layout.addWidget(footer)

# --- Professional Market View ---
class MarketView(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.thread = None 
        self._auto_update_started = False
        self.init_ui()

    def init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(20, 20, 20, 20)
        self.main_layout.setSpacing(20)
        self.setStyleSheet("background-color: #f4f7f6;")

        # --- TOP ACTION BAR ---
        top_bar = QHBoxLayout()
        
        title_container = QVBoxLayout()
        title = QLabel("Tableau de Bord des Devises")
        title.setStyleSheet("font-size: 26px; font-weight: 800; color: #2c3e50;")
        subtitle = QLabel("Données en temps réel du marché parallèle (Square Port Saïd)")
        subtitle.setStyleSheet("color: #7f8c8d; font-size: 13px;")
        title_container.addWidget(title)
        title_container.addWidget(subtitle)
        
        self.btn_update = QPushButton(" Actualiser les Taux")
        self.btn_update.setCursor(Qt.PointingHandCursor)
        self.btn_update.setIcon(qta.icon("fa5s.sync-alt", color="white"))
        self.btn_update.setStyleSheet("""
            QPushButton {
                background-color: #3498db; color: white; padding: 10px 20px; 
                border-radius: 8px; font-weight: bold; font-size: 14px;
            }
            QPushButton:hover { background-color: #2980b9; }
            QPushButton:disabled { background-color: #bdc3c7; }
        """)
        self.btn_update.clicked.connect(self.start_manual_update)
        
        top_bar.addLayout(title_container)
        top_bar.addStretch()
        top_bar.addWidget(self.btn_update)
        self.main_layout.addLayout(top_bar)

        # Progress bar fine line
        self.progress = QProgressBar()
        self.progress.setFixedHeight(4)
        self.progress.setTextVisible(False)
        self.progress.setStyleSheet("QProgressBar::chunk { background-color: #3498db; }")
        self.progress.setVisible(False)
        self.main_layout.addWidget(self.progress)

        # --- HORIZONTAL CARDS SCROLL ---
        self.cards_scroll = QScrollArea()
        self.cards_scroll.setWidgetResizable(True)
        self.cards_scroll.setFrameShape(QFrame.NoFrame)
        self.cards_scroll.setFixedHeight(180) # زيادة طفيفة لراحة التمرير
        self.cards_scroll.setStyleSheet("background: transparent;")
        
        self.cards_widget = QWidget()
        self.cards_layout = QHBoxLayout(self.cards_widget)
        self.cards_layout.setContentsMargins(0, 5, 0, 5)
        self.cards_layout.setSpacing(15)
        self.cards_scroll.setWidget(self.cards_widget)
        
        self.main_layout.addWidget(self.cards_scroll)

        # --- CENTER CONTENT (TABS) ---
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #e0e0e0; background: white; border-radius: 10px; }
            QTabBar::tab { 
                padding: 12px 30px; font-weight: bold; color: #7f8c8d; background: #f8f9fa;
                border-top-left-radius: 8px; border-top-right-radius: 8px;
            }
            QTabBar::tab:selected { color: #3498db; background: white; border-bottom: 3px solid #3498db; }
        """)

        # Tab 1: Detailed Table & Calculator
        self.tab_data = QWidget()
        self.setup_data_tab()
        self.tabs.addTab(self.tab_data, "Analyse & Calculateur")

        # Tab 2: Visual History
        self.tab_charts = QWidget()
        self.setup_charts_tab()
        self.tabs.addTab(self.tab_charts, "Graphiques Historiques")

        self.main_layout.addWidget(self.tabs)
        
        defer_initial_load(self, self.refresh_data)

    def refresh_data(self):
        self.refresh_view()
        if not self._auto_update_started:
            QTimer.singleShot(1000, self._start_auto_update_once)

    def _start_auto_update_once(self):
        if self._auto_update_started or not self.isVisible():
            return
        self._auto_update_started = True
        self.start_auto_update()

    def setup_data_tab(self):
        layout = QHBoxLayout(self.tab_data)
        
        # Left Side: Detailed Table
        left_side = QVBoxLayout()
        table_label = QLabel("📊 Détails des Devises")
        table_label.setStyleSheet("font-weight: bold; color: #2c3e50; font-size: 15px;")
        left_side.addWidget(table_label)
        
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Devise", "Achat (1.00)", "Vente (1.00)", "Dernière MAJ"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setFrameShape(QFrame.NoFrame)
        self.table.setStyleSheet("QTableWidget { border: none; } QHeaderView::section { background-color: #f8f9fa; font-weight: bold; }")
        left_side.addWidget(self.table)
        
        layout.addLayout(left_side, 7)
        
        # Right Side: Quick Converter
        right_side = QVBoxLayout()
        conv_group = QGroupBox("🧮 Convertisseur Rapide")
        conv_group.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #e0e0e0; border-radius: 10px; margin-top: 10px; }")
        conv_layout = QVBoxLayout(conv_group)
        
        conv_layout.addWidget(QLabel("Montant en Devise:"))
        self.input_amount = QLineEdit()
        self.input_amount.setPlaceholderText("Ex: 100")
        self.input_amount.setStyleSheet("padding: 10px; font-size: 16px; border-radius: 5px; border: 1px solid #ddd;")
        self.input_amount.textChanged.connect(self.calculate_conversion)
        conv_layout.addWidget(self.input_amount)
        
        conv_layout.addWidget(QLabel("Résultat en Dinars (Vente):"))
        self.lbl_conv_result = QLabel("0.00 DA")
        self.lbl_conv_result.setStyleSheet("font-size: 24px; font-weight: bold; color: #2c3e50; background: #ecf0f1; padding: 15px; border-radius: 8px;")
        self.lbl_conv_result.setAlignment(Qt.AlignCenter)
        conv_layout.addWidget(self.lbl_conv_result)
        
        conv_layout.addStretch()
        right_side.addWidget(conv_group)
        layout.addLayout(right_side, 3)

    def setup_charts_tab(self):
        layout = QVBoxLayout(self.tab_charts)
        layout.setContentsMargins(10, 10, 10, 10)
        
        self.figure = Figure(figsize=(10, 6), dpi=100, facecolor='#ffffff')
        self.canvas = FigureCanvas(self.figure)
        layout.addWidget(self.canvas)

    def refresh_view(self):
        latest_rates = self.manager.market.get_latest_rates()
        if not latest_rates: return

        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()

        priority_config = {
            'Euro': {'color': '#2980b9', 'icon': 'fa5s.euro-sign', 'label': 'EURO (1€)'},
            'Dollar US': {'color': '#27ae60', 'icon': 'fa5s.dollar-sign', 'label': 'DOLLAR (1$)'},
            'Riyal Qatari': {'color': '#8e44ad', 'icon': 'fa5s.gem', 'label': 'RIYAL (1QAR)'},
            'Dirham UAE': {'color': '#16a085', 'icon': 'fa5s.landmark', 'label': 'DIRHAM (1AED)'}
        }

        for rate in latest_rates:
            name = rate['currency_name']
            if name in priority_config:
                cfg = priority_config[name]
                card = CurrencyCard(cfg['label'], float(rate['buy_price']), float(rate['sell_price']), cfg['color'], cfg['icon'])
                self.cards_layout.addWidget(card)
        
        self.cards_layout.addStretch()

        self.table.setRowCount(0)
        for row_idx, rate in enumerate(latest_rates):
            self.table.insertRow(row_idx)
            self.table.setItem(row_idx, 0, QTableWidgetItem(rate['currency_name']))
            self.table.setItem(row_idx, 1, QTableWidgetItem(f"{float(rate['buy_price']):,.2f} DA"))
            self.table.setItem(row_idx, 2, QTableWidgetItem(f"{float(rate['sell_price']):,.2f} DA"))
            d_str = rate['retrieved_at'].strftime("%d/%m/%Y %H:%M") if hasattr(rate['retrieved_at'], 'strftime') else str(rate['retrieved_at'])
            self.table.setItem(row_idx, 3, QTableWidgetItem(d_str))

    def plot_professional_graph(self):
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        history = self.manager.market.get_all_currencies_history(days=30)
        
        if not history:
            ax.text(0.5, 0.5, "Données insuffisantes", ha='center', va='center')
            self.canvas.draw()
            return

        data_map = {}
        for row in history:
            curr = row['currency_name']
            if curr not in data_map: data_map[curr] = {'dates': [], 'vals': []}
            data_map[curr]['dates'].append(row['date_day'])
            data_map[curr]['vals'].append(float(row['avg_price']))

        # تلوين العملات الرئيسية في الرسم البياني
        colors_map = {
            'Euro': '#2980b9', 'Dollar US': '#27ae60', 
            'Pound Sterling': '#8e44ad', 'Dollar Canadien': '#c0392b',
            'Dirham UAE': '#16a085', 'Riyal Saoudien': '#2ecc71', 'Riyal Qatari': '#9b59b6'
        }
        
        for curr, d in data_map.items():
            # عرض فقط أول 6 عملات في الرسم لتجنب الازدحام أو استخدام ألوان عشوائية للبقية
            col = colors_map.get(curr, '#7f8c8d')
            ax.plot(d['dates'], d['vals'], marker='o', markersize=4, linewidth=2, label=curr, color=col)
            ax.fill_between(d['dates'], d['vals'], alpha=0.05, color=col)

        ax.set_title("Évolution des Taux (30 jours)", fontsize=11, fontweight='bold')
        ax.legend(loc='best', frameon=False, fontsize=8, ncol=2)
        ax.grid(True, linestyle='--', alpha=0.3)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        
        self.figure.tight_layout()
        self.canvas.draw()

    def calculate_conversion(self):
        try:
            val = float(self.input_amount.text())
            latest_rates = self.manager.market.get_latest_rates()
            if latest_rates:
                # التحويل الافتراضي يعتمد على السعر الأول في القائمة (غالباً اليورو)
                price = float(latest_rates[0]['sell_price'])
                total = val * price
                self.lbl_conv_result.setText(f"{total:,.2f} DA")
        except:
            self.lbl_conv_result.setText("0.00 DA")

    def start_auto_update(self):
        # Prevent starting a new thread if one is already running
        if self.thread is not None and self.thread.isRunning():
            return

        self.progress.setVisible(True)
        self.progress.setRange(0, 0) # Indeterminate mode
        
        self.thread = AutoFetcherThread(self.manager)
        self.thread.finished.connect(self.on_update_finished)
        # cleanup the thread object when done
        self.thread.finished.connect(self.thread.deleteLater) 
        self.thread.start()

    def start_manual_update(self):
        self.btn_update.setEnabled(False)
        self.start_auto_update()

    def on_update_finished(self, success, msg):
        self.progress.setVisible(False)
        self.btn_update.setEnabled(True)
        
        if success:
            self.refresh_view()
        elif self.sender() == self.thread: 
            # Only show error if it came from the thread (and not during close)
            # Use try-catch or check isVisible to prevent popup during app shutdown
            if self.isVisible():
                QMessageBox.critical(self, "Erreur", f"Échec de la mise à jour : {msg}")
        
        # Reset thread reference
        self.thread = None

    def closeEvent(self, event):
        """
        Handle the widget closing event. 
        Ensures the thread is finished before the widget is destroyed.
        """
        if self.thread is not None and self.thread.isRunning():
            # Since requests is blocking, we can't easily 'interrupt' it,
            # but we can ensure the UI waits for it to finish/die gracefully.
            self.thread.quit()
            self.thread.wait() 
        super().closeEvent(event)
