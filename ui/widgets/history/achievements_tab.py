# ui/widgets/history/achievements_tab.py

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame, QLineEdit,
    QDateEdit, QTreeWidget, QTreeWidgetItem, QHeaderView, QGroupBox,
    QMessageBox, QTabWidget, QTableWidget, QTableWidgetItem, QMenu, QDialog
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QFont
import qtawesome as qta
import datetime

from ui.deferred_loading import defer_initial_load


def _versement_type_label(value):
    code = str(value or "").strip().upper()
    labels = {
        "ACOMPTE_PRODUIT": "Versement sur produit",
        "PAIEMENT_FACTURE": "Versement facture",
        "PAIEMENT_VERSEMENT": "Paiement versement",
        "VERSEMENT_PRODUIT": "Versement sur produit",
        "VERSEMENT_POIDS": "Versement poids",
        "VERSEMENT_LIBRE": "Versement libre",
        "WALLET_USE": "Solde libre utilisé",
        "CREDIT_CLIENT": "Crédit client",
    }
    return labels.get(code, str(value or "").replace("_", " "))


def _payment_amount_text(amount, currency_code="DZD", rate=1.0, paid_weight=0.0):
    amount = float(amount or 0)
    rate = float(rate or 1.0)
    paid_weight = float(paid_weight or 0)
    base_equiv = amount * rate
    code = str(currency_code or "DZD")

    if code == "DZD":
        text = f"{amount:,.2f} DA"
    elif code in {"OR", "ARG"}:
        text = f"{amount:.3f}g {code} (≈ {base_equiv:,.2f} DA)"
    else:
        text = f"{amount:,.2f} {code} (≈ {base_equiv:,.2f} DA)"

    if paid_weight > 0.005 and code not in {"OR", "ARG"}:
        text += f" / {paid_weight:.3f} g"
    return text, base_equiv


# ==========================================
# 🟢 نافذة عرض تفاصيل الفاتورة الشاملة
# ==========================================
class SaleDetailsDialog(QDialog):
    def __init__(self, sale_id, manager, parent=None):
        super().__init__(parent)
        self.sale_id = sale_id
        self.manager = manager
        self.setWindowTitle(f"Détails de la Vente #{self.sale_id:05d}")
        self.resize(850, 650)
        self.setStyleSheet("""
            QDialog { background-color: #f4f6f9; }
            QTabWidget::pane { border: 1px solid #bdc3c7; background: #ffffff; border-radius: 4px; }
            QTabBar::tab { font-size: 13px; font-weight: bold; padding: 8px 15px; background: #ecf0f1; border: 1px solid #bdc3c7; border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }
            QTabBar::tab:selected { background: #ffffff; color: #2980b9; border-top: 3px solid #2980b9; }
            QTableWidget { font-size: 13px; border: none; alternate-background-color: #f8f9fa; }
            QHeaderView::section { background-color: #2c3e50; color: white; font-weight: bold; padding: 6px; border: none; border-right: 1px solid #34495e; }
        """)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        sale_info = {}
        items = []
        transactions = []
        acomptes = []

        # 🟢 جلب كافة التفاصيل من قاعدة البيانات
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                # 1. معلومات الفاتورة والزبون
                cursor.execute("""
                    SELECT s.*, c.name as client_name, c.phone 
                    FROM Sales s 
                    LEFT JOIN Clients c ON s.client_id = c.id 
                    WHERE s.id = %s
                """, (self.sale_id,))
                sale_info = cursor.fetchone()

                # 2. المنتجات المباعة
                cursor.execute("""
                    SELECT si.*, i.name as product_name, i.barcode 
                    FROM SaleItems si 
                    JOIN Inventory i ON si.inventory_id = i.id 
                    WHERE si.sale_id = %s
                """, (self.sale_id,))
                items = cursor.fetchall()

                # 3. الدفعات المالية في الصندوق (الخزينة)
                cursor.execute("""
                    SELECT mt.*, c.code as curr_code, c.exchange_rate 
                    FROM MoneyTransactions mt 
                    JOIN Currencies c ON mt.currency_id = c.id 
                    WHERE mt.related_sale_id = %s AND mt.amount > 0 AND mt.transaction_type = 'SALE'
                """, (self.sale_id,))
                transactions = cursor.fetchall()

                # 4. دفعات الزبون (عربون/أقساط)
                cursor.execute("""
                    SELECT
                        cp.payment_date,
                        cp.amount,
                        COALESCE(cp.purchased_weight, 0) AS paid_weight,
                        cp.payment_type,
                        cp.document_type,
                        cp.notes,
                        cp.receipt_number,
                        cp.versement_operation_id
                    FROM ClientPayments cp
                    WHERE cp.sale_id = %s

                    UNION ALL

                    SELECT
                        cvp.payment_date,
                        GREATEST(COALESCE(cvp.amount_base, 0), COALESCE(cvp.amount, 0)) AS amount,
                        COALESCE(cvp.paid_weight, 0) AS paid_weight,
                        v.versement_type AS payment_type,
                        'VERSEMENT' AS document_type,
                        CONCAT_WS(' | ', NULLIF(v.versement_number, ''), NULLIF(cvp.notes, '')) AS notes,
                        v.versement_number AS receipt_number,
                        v.id AS versement_operation_id
                    FROM ClientVersementPayments cvp
                    JOIN ClientVersements v ON v.id = cvp.versement_id
                    LEFT JOIN Sales s_source ON s_source.source_versement_id = v.id
                    WHERE COALESCE(v.linked_sale_id, s_source.id) = %s
                      AND (
                          GREATEST(COALESCE(cvp.amount_base, 0), COALESCE(cvp.amount, 0)) > 0.05
                          OR COALESCE(cvp.paid_weight, 0) > 0.005
                      )
                      AND COALESCE(cvp.source_type, '') <> 'CORRECTION'
                      AND COALESCE(cvp.payment_method, '') <> 'REVERSAL'
                      AND NOT EXISTS (
                          SELECT 1
                          FROM ClientVersementPayments cvp_reversal
                          WHERE cvp_reversal.versement_id = cvp.versement_id
                            AND cvp_reversal.source_type = 'CORRECTION'
                            AND cvp_reversal.payment_method = 'REVERSAL'
                            AND cvp_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp.id, '%')
                          LIMIT 1
                      )
                    ORDER BY payment_date ASC
                """, (self.sale_id, self.sale_id))
                acomptes = cursor.fetchall()
        except Exception as e:
            print(f"Error loading details: {e}")

        if not sale_info:
            layout.addWidget(QLabel("Erreur : Impossible de charger les détails de cette vente."))
            return

        # 🟢 بناء قسم المعلومات العامة (Header)
        header_frame = QFrame()
        header_frame.setStyleSheet("background-color: white; border: 1px solid #dcdde1; border-radius: 8px;")
        h_layout = QVBoxLayout(header_frame)
        h_layout.setContentsMargins(15, 15, 15, 15)

        dt_str = sale_info['sale_date'].strftime("%Y-%m-%d %H:%M")
        status = sale_info['payment_status']
        status_color = "#27ae60" if status == 'Paid' else "#e67e22" if status == 'Partial' else "#c0392b"
        status_text = "Payée" if status == 'Paid' else "Partielle" if status == 'Partial' else "Non Payée"

        info_html = f"""
        <table width="100%" style="font-size: 14px; color: #2c3e50;">
            <tr>
                <td width="33%"><b>N° Vente :</b> #{sale_info['id']:05d}</td>
                <td width="33%"><b>Client :</b> {sale_info['client_name'] or 'Passager'}</td>
                <td width="33%"><b>Statut :</b> <span style="color: {status_color}; font-weight: bold;">{status_text}</span></td>
            </tr>
            <tr>
                <td style="padding-top: 8px;"><b>Date :</b> {dt_str}</td>
                <td style="padding-top: 8px;"><b>Poids Total :</b> {float(sale_info['total_weight'] or 0):.3f} g</td>
                <td style="padding-top: 8px;"><b>Total Brut :</b> {float(sale_info['total_amount'] or 0):,.2f} DA</td>
            </tr>
            <tr>
                <td style="padding-top: 8px;"><b>Remise :</b> {float(sale_info['discount'] or 0):,.2f} DA</td>
                <td style="padding-top: 8px;"><b>Net à Payer :</b> <span style="color:#2980b9; font-weight:bold;">{float(sale_info['final_amount'] or 0):,.2f} DA</span></td>
                <td style="padding-top: 8px;"><b>Payé Total :</b> <span style="color:#27ae60; font-weight:bold;">{float(sale_info['paid_amount'] or 0):,.2f} DA</span></td>
            </tr>
        </table>
        """
        lbl_info = QLabel(info_html)
        h_layout.addWidget(lbl_info)
        layout.addWidget(header_frame)

        # 🟢 التبويبات للتفاصيل
        tabs = QTabWidget()

        # 1. تبويب المنتجات
        tab_items = QTableWidget(len(items), 5)
        tab_items.setHorizontalHeaderLabels(["Code", "Produit", "Poids/Qté", "Prix Vendu", "Bénéfice"])
        tab_items.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for i, it in enumerate(items):
            tab_items.setItem(i, 0, QTableWidgetItem(it['barcode'] or ''))
            tab_items.setItem(i, 1, QTableWidgetItem(it['product_name'] or ''))
            
            w = float(it['sold_weight'] or 0)
            tab_items.setItem(i, 2, QTableWidgetItem(f"{w:.3f} g" if w > 0 else f"{it['quantity']} pcs"))
            
            price = float(it['sold_price'] or 0)
            cost = float(it['cost_price'] or 0)
            profit = price - cost
            
            it_price = QTableWidgetItem(f"{price:,.2f} DA")
            it_price.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            tab_items.setItem(i, 3, it_price)
            
            it_prof = QTableWidgetItem(f"{profit:,.2f} DA")
            it_prof.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_prof.setForeground(QColor("#27ae60") if profit >= 0 else QColor("#c0392b"))
            tab_items.setItem(i, 4, it_prof)
        
        tabs.addTab(tab_items, "🛍️ Articles Vendus")

        # 2. تبويب الدفعات (في الصندوق)
        tab_trans = QTableWidget(len(transactions), 4)
        tab_trans.setHorizontalHeaderLabels(["Date", "Devise", "Montant Reçu", "Équivalent (DA)"])
        tab_trans.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for i, tr in enumerate(transactions):
            d_str = tr['transaction_date'].strftime("%Y-%m-%d %H:%M")
            tab_trans.setItem(i, 0, QTableWidgetItem(d_str))
            tab_trans.setItem(i, 1, QTableWidgetItem(tr['curr_code']))
            
            amt = float(tr['amount'])
            rate = float(tr['exchange_rate'] or 1.0)
            equiv = amt * rate
            
            it_amt = QTableWidgetItem(f"{amt:,.2f}")
            it_amt.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            tab_trans.setItem(i, 2, it_amt)
            
            it_eq = QTableWidgetItem(f"{equiv:,.2f} DA")
            it_eq.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_eq.setForeground(QColor("#2980b9"))
            tab_trans.setItem(i, 3, it_eq)

        tabs.addTab(tab_trans, "🗄️ Entrées en Caisse")

        # 3. تبويب دفعات الأقساط (Versements)
        tab_ac = QTableWidget(len(acomptes), 4)
        tab_ac.setHorizontalHeaderLabels(["Date", "Type", "Montant", "Notes"])
        tab_ac.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        for i, ac in enumerate(acomptes):
            d_str = ac['payment_date'].strftime("%Y-%m-%d %H:%M") if hasattr(ac['payment_date'], 'strftime') else str(ac['payment_date'])
            tab_ac.setItem(i, 0, QTableWidgetItem(d_str))
            
            ptype = _versement_type_label(ac.get('payment_type'))
            it_type = QTableWidgetItem(ptype)
            ptype_key = ptype.lower()
            it_type.setForeground(
                QColor("#e67e22")
                if "acompte" in ptype_key or "versement" in ptype_key
                else QColor("#8e44ad")
            )
            tab_ac.setItem(i, 1, it_type)

            amount_text, _base_equiv = _payment_amount_text(
                ac.get("amount"),
                "DZD",
                1.0,
                ac.get("paid_weight"),
            )
            it_amt = QTableWidgetItem(amount_text)
            it_amt.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_amt.setForeground(QColor("#27ae60"))
            tab_ac.setItem(i, 2, it_amt)
            
            tab_ac.setItem(i, 3, QTableWidgetItem(ac.get('notes') or ''))

        tabs.addTab(tab_ac, "💳 Acomptes & Versements")

        layout.addWidget(tabs)

        btn_close = QPushButton("Fermer")
        btn_close.setFixedHeight(40)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("background-color: #34495e; color: white; border-radius: 6px; font-weight: bold;")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close, alignment=Qt.AlignRight)

# ==========================================
# 🟢 الكلاس الرئيسي للإحصائيات
# ==========================================
class AchievementsTab(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # ==========================================
        # 1. شريط الفلاتر 
        # ==========================================
        filter_frame = QFrame()
        filter_frame.setStyleSheet("background-color: white; border-radius: 8px; border: 1px solid #bdc3c7; padding: 5px;")
        filter_layout = QHBoxLayout(filter_frame)
        
        quick_btns_layout = QHBoxLayout()
        quick_btns_layout.setSpacing(2)
        
        btn_style = """
            QPushButton { background-color: #f1f2f6; border: 1px solid #dcdde1; border-radius: 4px; padding: 3px 8px; font-size: 11px; color: #2c3e50; }
            QPushButton:hover { background-color: #eccc68; color: #2f3542; }
        """
        
        btn_today = QPushButton("Auj")
        btn_today.setStyleSheet(btn_style)
        btn_today.clicked.connect(lambda: self.set_quick_date(0))
        
        btn_week = QPushButton("7J")
        btn_week.setStyleSheet(btn_style)
        btn_week.clicked.connect(lambda: self.set_quick_date(7))
        
        btn_month = QPushButton("30J")
        btn_month.setStyleSheet(btn_style)
        btn_month.clicked.connect(lambda: self.set_quick_date(30))
        
        btn_year = QPushButton("1 An")
        btn_year.setStyleSheet(btn_style)
        btn_year.clicked.connect(lambda: self.set_quick_date(365))
        
        quick_btns_layout.addWidget(btn_today)
        quick_btns_layout.addWidget(btn_week)
        quick_btns_layout.addWidget(btn_month)
        quick_btns_layout.addWidget(btn_year)
        
        filter_layout.addLayout(quick_btns_layout)
        
        lbl_sep = QLabel(" | ")
        lbl_sep.setStyleSheet("color: #bdc3c7; font-weight: bold;")
        filter_layout.addWidget(lbl_sep)
        
        filter_layout.addWidget(QLabel("<b>📅 Du :</b>"))
        self.date_from = QDateEdit(QDate.currentDate())
        self.date_from.setCalendarPopup(True)
        filter_layout.addWidget(self.date_from)
        
        filter_layout.addWidget(QLabel("<b>Au :</b>"))
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        filter_layout.addWidget(self.date_to)
        
        self.inp_search = QLineEdit()
        self.inp_search.setPlaceholderText("🔍 Rechercher un client...")
        self.inp_search.setFixedWidth(200)
        self.inp_search.setStyleSheet("padding: 4px 8px; border: 1px solid #bdc3c7; border-radius: 4px; font-size: 13px; background-color: #fff;")
        self.inp_search.textChanged.connect(self.load_data) 
        filter_layout.addWidget(self.inp_search)
        
        btn_refresh = QPushButton(" Actualiser")
        btn_refresh.setIcon(qta.icon("fa5s.sync", color="#2980b9"))
        btn_refresh.setStyleSheet("background-color: #ecf0f1; border: 1px solid #bdc3c7; padding: 4px 15px; border-radius: 4px; font-weight: bold;")
        btn_refresh.clicked.connect(self.load_data)
        filter_layout.addWidget(btn_refresh)
        filter_layout.addStretch()
        layout.addWidget(filter_frame)

        # ==========================================
        # 2. ملخص الواجهة (Dashboard)
        # ==========================================
        summary_group = QGroupBox("📊 Résumé Global (Totaux de la période)")
        summary_group.setStyleSheet("""
            QGroupBox { font-size: 14px; font-weight: bold; color: #2c3e50; border: 1px solid #dcdde1; border-radius: 6px; margin-top: 5px; background-color: #fdfefe;} 
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #2980b9;}
        """)
        summary_layout = QHBoxLayout(summary_group)

        box_style = "background-color: {bg}; border: 1px solid {border}; border-radius: 6px; padding: 10px;"
        
        self.lbl_tot_recette = QLabel("<b>💰 Ventes (Recette)</b><br>0.00")
        self.lbl_tot_recette.setStyleSheet(box_style.format(bg="#eafaf1", border="#2ecc71") + "color: #27ae60; font-size: 14px;")
        
        self.lbl_tot_versements = QLabel("<b>💵 Versements (Entrées)</b><br>0.00 DA")
        self.lbl_tot_versements.setStyleSheet(box_style.format(bg="#ebf5fb", border="#3498db") + "color: #2980b9; font-size: 14px;")

        self.lbl_tot_profit = QLabel("<b>📈 Bénéfice Brut</b><br>0.00 DA")
        self.lbl_tot_profit.setStyleSheet(box_style.format(bg="#e8f6f3", border="#1abc9c") + "color: #117a65; font-size: 14px;")

        self.lbl_tot_ps = QLabel("<b>📦 Poids Sorti (P.S)</b><br>0.000 g")
        self.lbl_tot_ps.setStyleSheet(box_style.format(bg="#fef9e7", border="#f1c40f") + "color: #d35400; font-size: 14px;")

        self.lbl_tot_oc = QLabel("<b>⚖️ Or Cassé (O.C)</b><br>0.000 g")
        self.lbl_tot_oc.setStyleSheet(box_style.format(bg="#ebdef0", border="#af7ac5") + "color: #8e44ad; font-size: 14px;")

        self.lbl_tot_tpe = QLabel("<b>💳 TPE</b><br>0.00 DA")
        self.lbl_tot_tpe.setStyleSheet(box_style.format(bg="#e8f8f5", border="#1abc9c") + "color: #16a085; font-size: 14px;")

        self.lbl_tot_frais = QLabel("<b>📉 Total Frais</b><br>0.00 DA")
        self.lbl_tot_frais.setStyleSheet(box_style.format(bg="#fdedec", border="#e74c3c") + "color: #c0392b; font-size: 14px;")

        summary_layout.addWidget(self.lbl_tot_recette)
        summary_layout.addWidget(self.lbl_tot_versements) 
        summary_layout.addWidget(self.lbl_tot_profit)
        summary_layout.addWidget(self.lbl_tot_ps)
        summary_layout.addWidget(self.lbl_tot_oc)
        summary_layout.addWidget(self.lbl_tot_tpe)
        summary_layout.addWidget(self.lbl_tot_frais)

        layout.addWidget(summary_group)

        # ==========================================
        # 3. نظام التبويبات (Tabs) 
        # ==========================================
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabBar::tab { font-size: 14px; font-weight: bold; padding: 10px 20px; background: #ecf0f1; border: 1px solid #bdc3c7; border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; color: #34495e;}
            QTabBar::tab:selected { background: #ffffff; color: #2980b9; border-top: 3px solid #2980b9; }
            QTabWidget::pane { border: 1px solid #bdc3c7; background: #ffffff; border-radius: 4px; }
        """)

        # --- Tab 1: Ventes ---
        self.tab_sales = QWidget()
        sales_layout = QVBoxLayout(self.tab_sales)
        sales_layout.setContentsMargins(5, 5, 5, 5)

        self.tree = QTreeWidget()
        cols_tree = ["Désignation / Date", "Poids (P.S)", "Recette (Détails des Devises)", "Bénéfice (DA)", "Or Cassé (O.C)", "TPE (DA)", "Vendeur", "Observations"]
        self.tree.setHeaderLabels(cols_tree)
        self.tree.setAlternatingRowColors(True)
        self.tree.setStyleSheet("""
            QTreeWidget { border: none; background-color: white; font-size: 13px; outline: none; }
            QTreeWidget::item { padding: 8px; border-bottom: 1px solid #f1f2f6; }
            QTreeWidget::item:selected { background-color: #3498db; color: white; }
            QHeaderView::section { background-color: #2c3e50; color: white; font-weight: bold; padding: 8px; border: none; border-right: 1px solid #34495e; }
        """)
        
        # 🟢 تفعيل قائمة الزر الأيمن (Context Menu) للجدول
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_context_menu)

        header_tree = self.tree.header()
        header_tree.setSectionResizeMode(0, QHeaderView.Stretch)
        header_tree.setSectionResizeMode(2, QHeaderView.Stretch) 
        for i in [1, 3, 4, 5, 6, 7]:
            header_tree.setSectionResizeMode(i, QHeaderView.ResizeToContents)

        self.tree.itemDoubleClicked.connect(self.on_item_double_clicked)
        sales_layout.addWidget(self.tree)
        self.tabs.addTab(self.tab_sales, "🛒 Mouvements & Ventes")

        # --- Tab 2: Versements ---
        self.tab_versements = QWidget()
        vers_layout = QVBoxLayout(self.tab_versements)
        vers_layout.setContentsMargins(5, 5, 5, 5)

        self.table_versements = QTableWidget(0, 5)
        cols_vers = ["Date & Heure", "Client", "Montant Versé (Détails)", "Type d'Opération", "Notes / Vente Réf."]
        self.table_versements.setHorizontalHeaderLabels(cols_vers)
        self.table_versements.setAlternatingRowColors(True)
        self.table_versements.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_versements.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table_versements.setStyleSheet("""
            QTableWidget { border: none; background-color: white; font-size: 13px; outline: none; }
            QTableWidget::item { padding: 8px; border-bottom: 1px solid #f1f2f6; }
            QTableWidget::item:selected { background-color: #27ae60; color: white; }
            QHeaderView::section { background-color: #2980b9; color: white; font-weight: bold; padding: 8px; border: none; border-right: 1px solid #2471a3; }
        """)

        header_vers = self.table_versements.horizontalHeader()
        header_vers.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header_vers.setSectionResizeMode(1, QHeaderView.Stretch)
        header_vers.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header_vers.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header_vers.setSectionResizeMode(4, QHeaderView.Stretch)

        vers_layout.addWidget(self.table_versements)
        self.tabs.addTab(self.tab_versements, "💰 Versements & Dettes Récupérées")

        layout.addWidget(self.tabs)
        defer_initial_load(self, self.load_data)

    # ==========================================
    # 🟢 دوال قائمة الزر الأيمن
    # ==========================================
    def show_context_menu(self, position):
        item = self.tree.itemAt(position)
        if not item: return
        
        data = item.data(0, Qt.UserRole)
        # التحقق مما إذا كان العنصر هو فاتورة (Sale)
        if data and data.get('type') == 'sale':
            menu = QMenu()
            menu.setStyleSheet("""
                QMenu { background-color: white; border: 1px solid #bdc3c7; font-size: 14px; }
                QMenu::item { padding: 8px 25px; color: #2c3e50; }
                QMenu::item:selected { background-color: #3498db; color: white; }
            """)
            action_details = menu.addAction("👁️ Afficher les détails de la vente")
            
            action = menu.exec(self.tree.viewport().mapToGlobal(position))
            
            if action == action_details:
                sale_id = data.get('sale_id')
                if sale_id:
                    self.show_sale_details(sale_id)

    def show_sale_details(self, sale_id):
        dlg = SaleDetailsDialog(sale_id, self.manager, self)
        dlg.exec()

    # ==========================================

    def set_quick_date(self, days_back):
        end_date = QDate.currentDate()
        start_date = end_date.addDays(-days_back)
        self.date_to.setDate(end_date)
        self.date_from.setDate(start_date)
        self.load_data()

    def load_data(self):
        self.tree.clear()
        self.table_versements.setRowCount(0)
        
        d_from = self.date_from.date().toString("yyyy-MM-dd 00:00:00")
        d_to = self.date_to.date().toString("yyyy-MM-dd 23:59:59")
        search_query = self.inp_search.text().strip().lower()
        
        try:
            with self.manager.db.get_db_connection() as conn:
                cursor = conn.cursor(dictionary=True)
                
                cursor.execute("""
                    SELECT SUM(weight) as tot_oc FROM ClientGoldDeposits 
                    WHERE transaction_type = 'DEPOSIT' AND transaction_date BETWEEN %s AND %s
                """, (d_from, d_to))
                tot_oc = float(cursor.fetchone()['tot_oc'] or 0)

                cursor.execute("""
                    SELECT SUM(mt.amount) as tot_tpe 
                    FROM MoneyTransactions mt 
                    JOIN Currencies c ON mt.currency_id = c.id
                    WHERE c.code = 'TPE' AND mt.transaction_date BETWEEN %s AND %s
                """, (d_from, d_to))
                tot_tpe = float(cursor.fetchone()['tot_tpe'] or 0)

                cursor.execute("""
                    SELECT SUM(amount) as tot_frais FROM Expenses
                    WHERE expense_date BETWEEN %s AND %s
                """, (d_from, d_to))
                tot_frais = float(cursor.fetchone()['tot_frais'] or 0)

                # ==========================================
                # 🛒 تعبئة بيانات المبيعات (Tab 1)
                # ==========================================
                cursor.execute("""
                    SELECT s.id, 
                           MAX(s.sale_date) as sale_date, 
                           MAX(s.final_amount) as final_amount, 
                           MAX(s.total_cost) as total_cost, 
                           MAX(s.total_weight) as total_weight, 
                           MAX(s.discount) as discount,
                           MAX(c.name) as client_name, 
                           COALESCE(MAX(u_sess.username), MAX(u_mt.username), 'Système') as username
                    FROM Sales s
                    LEFT JOIN Clients c ON s.client_id = c.id
                    LEFT JOIN MoneyTransactions mt ON mt.related_sale_id = s.id
                    LEFT JOIN RegisterSessions rs ON mt.session_id = rs.id
                    LEFT JOIN Users u_sess ON rs.user_id = u_sess.id
                    LEFT JOIN Users u_mt ON mt.user_id = u_mt.id
                    WHERE s.sale_date BETWEEN %s AND %s
                    GROUP BY s.id
                    ORDER BY sale_date DESC
                """, (d_from, d_to))
                sales = cursor.fetchall()
                
                font_bold = QFont()
                font_bold.setBold(True)
                
                global_recette = 0.0
                global_profit = 0.0
                global_weight = 0.0
                vendeurs_stats = {} 

                for sale in sales:
                    client = sale['client_name'] or 'Passager'
                    
                    if search_query and search_query not in client.lower():
                        continue

                    sale_id = sale['id']
                    
                    cursor.execute("""
                        SELECT SUM(amount) as s_tpe FROM MoneyTransactions mt
                        JOIN Currencies c ON mt.currency_id = c.id
                        WHERE mt.related_sale_id = %s AND c.code = 'TPE'
                    """, (sale_id,))
                    t_tpe = float(cursor.fetchone()['s_tpe'] or 0)

                    cursor.execute("""
                        SELECT mt.amount, c.code, c.exchange_rate 
                        FROM MoneyTransactions mt
                        JOIN Currencies c ON mt.currency_id = c.id
                        WHERE mt.related_sale_id = %s AND mt.amount > 0 AND mt.transaction_type = 'SALE'
                    """, (sale_id,))
                    payments = cursor.fetchall()
                    
                    payment_details = []
                    for p in payments:
                        amt = float(p['amount'])
                        code = p['code']
                        rate = float(p['exchange_rate'] or 1.0)
                        
                        if code == 'DZD':
                            payment_details.append(f"{amt:,.2f} DA")
                        elif code in ['OR', 'ARG']:
                            equiv_da = amt * rate
                            payment_details.append(f"{amt:.3f}g {code} (≈ {equiv_da:,.2f} DA)")
                        else:
                            equiv_da = amt * rate
                            payment_details.append(f"{amt:,.2f} {code} (≈ {equiv_da:,.2f} DA)")
                    
                    recette_display = " + ".join(payment_details) if payment_details else f"{float(sale['final_amount'] or 0):,.2f} DA"

                    dt_str = sale['sale_date'].strftime("%Y-%m-%d %H:%M")
                    vendeur_name = sale['username']
                    parent_title = f"📁 Vente #{sale_id} - Client: {client} ({dt_str})"
                    
                    sale_amount = float(sale['final_amount'] or 0)
                    sale_cost = float(sale['total_cost'] or 0)
                    sale_profit = sale_amount - sale_cost
                    
                    global_recette += sale_amount
                    global_profit += sale_profit
                    
                    parent_item = QTreeWidgetItem(self.tree)
                    parent_item.setText(0, parent_title)
                    parent_item.setText(2, recette_display)
                    parent_item.setText(3, f"{sale_profit:,.2f}")
                    parent_item.setText(4, "-") 
                    parent_item.setText(5, f"{t_tpe:,.2f}" if t_tpe else "-")
                    parent_item.setText(6, vendeur_name)
                    parent_item.setText(7, f"Remise: {sale['discount']} DA" if float(sale['discount'] or 0) > 0 else "")
                    
                    # 🟢 تحديث البيانات المرفقة بالسطر الأساسي لكي يتم استخدامها في قائمة الزر الأيمن
                    parent_item.setData(0, Qt.UserRole, {'type': 'sale', 'sale_id': sale_id})
                    
                    for i in range(8):
                        parent_item.setFont(i, font_bold)
                        parent_item.setBackground(i, QColor("#e8f8f5"))
                        parent_item.setForeground(i, QColor("#16a085"))
                    
                    parent_item.setForeground(3, QColor("#27ae60") if sale_profit >= 0 else QColor("#c0392b"))

                    cursor.execute("""
                        SELECT i.id as inventory_id, i.barcode, i.name as product_name, i.initial_cost, i.total_cost,
                               si.sold_weight, si.sold_price, si.cost_price, c.name as category_name
                        FROM SaleItems si
                        JOIN Inventory i ON si.inventory_id = i.id
                        LEFT JOIN Categories c ON i.category_id = c.id
                        WHERE si.sale_id = %s
                    """, (sale_id,))
                    items = cursor.fetchall()
                    
                    calculated_total_weight = 0.0 
                    
                    for item in items:
                        child = QTreeWidgetItem(parent_item)
                        prod_name = item['product_name'] or "Produit Inconnu"
                        sold_w = float(item['sold_weight'] or 0)
                        calculated_total_weight += sold_w
                        
                        item_price = float(item['sold_price'] or 0)
                        item_cost = float(item['cost_price'] or item['total_cost'] or item['initial_cost'] or 0)
                        item_profit = item_price - item_cost
                        
                        child.setText(0, f"      ↳ 💍 {prod_name}")
                        child.setText(1, f"{sold_w:.3f}")
                        child.setText(2, f"{item_price:,.2f}")
                        child.setText(3, f"{item_profit:,.2f}")
                        child.setText(4, "")
                        child.setText(5, "")
                        child.setText(6, "")
                        child.setText(7, f"Catégorie: {item['category_name']}" if item['category_name'] else "")
                        child.setForeground(0, QColor("#2c3e50"))
                        
                        font_child_profit = QFont()
                        font_child_profit.setBold(True)
                        child.setFont(3, font_child_profit)
                        child.setForeground(3, QColor("#27ae60") if item_profit >= 0 else QColor("#c0392b"))
                        
                        item['type'] = 'product'
                        child.setData(0, Qt.UserRole, item)

                    db_weight = float(sale['total_weight'] or 0)
                    final_weight = db_weight if db_weight > 0 else calculated_total_weight
                    parent_item.setText(1, f"{final_weight:.3f}")
                    
                    global_weight += final_weight
                    vendeurs_stats[vendeur_name] = vendeurs_stats.get(vendeur_name, 0.0) + final_weight

                for i in range(min(3, self.tree.topLevelItemCount())):
                    self.tree.topLevelItem(i).setExpanded(True)


                # ==========================================
                # 💰 تعبئة بيانات الدفعات والتسبيقات (Tab 2)
                # ==========================================
                cursor.execute("""
                    SELECT 
                        cp.payment_date as date, 
                        c.name as client, 
                        cp.amount as amount, 
                        COALESCE(cp.purchased_weight, 0) as paid_weight,
                        cp.payment_type as type, 
                        cp.notes as notes,
                        'DZD' as curr_code,
                        1.0 as rate
                    FROM ClientPayments cp
                    LEFT JOIN Clients c ON cp.client_id = c.id
                    WHERE cp.payment_date BETWEEN %s AND %s

                    UNION ALL

                    SELECT 
                        cw.transaction_date as date, 
                        c.name as client, 
                        cw.amount as amount, 
                        0 as paid_weight,
                        'VERSEMENT LIBRE / AVANCE' as type, 
                        cw.description as notes,
                        COALESCE(curr.code, 'DZD') as curr_code,
                        COALESCE(curr.exchange_rate, 1.0) as rate
                    FROM ClientWalletTransactions cw
                    LEFT JOIN Clients c ON cw.client_id = c.id
                    LEFT JOIN Currencies curr ON cw.currency_id = curr.id
                    WHERE cw.transaction_type = 'DEPOSIT' AND cw.transaction_date BETWEEN %s AND %s
                      AND (cw.description IS NULL OR cw.description NOT LIKE 'ACOMPTE_VENTE|%')

                    UNION ALL

                    SELECT
                        cvp.payment_date as date,
                        c.name as client,
                        GREATEST(COALESCE(cvp.amount_base, 0), COALESCE(cvp.amount, 0)) as amount,
                        COALESCE(cvp.paid_weight, 0) as paid_weight,
                        v.versement_type as type,
                        CONCAT_WS(
                            ' | ',
                            NULLIF(v.versement_number, ''),
                            CASE
                                WHEN s_linked.id IS NOT NULL THEN CONCAT(
                                    'Facture ',
                                    COALESCE(
                                        CASE WHEN NULLIF(s_linked.facture_number, '') LIKE 'F-%' THEN s_linked.facture_number END,
                                        CASE WHEN COALESCE(s_linked.facture_sequence, 0) > 0 THEN CONCAT('F-', LPAD(s_linked.facture_sequence, 6, '0')) END,
                                        NULLIF(s_linked.facture_number, ''),
                                        CONCAT('#', LPAD(s_linked.id, 5, '0'))
                                    )
                                )
                                WHEN s_source.id IS NOT NULL THEN CONCAT(
                                    'Facture ',
                                    COALESCE(
                                        CASE WHEN NULLIF(s_source.facture_number, '') LIKE 'F-%' THEN s_source.facture_number END,
                                        CASE WHEN COALESCE(s_source.facture_sequence, 0) > 0 THEN CONCAT('F-', LPAD(s_source.facture_sequence, 6, '0')) END,
                                        NULLIF(s_source.facture_number, ''),
                                        CONCAT('#', LPAD(s_source.id, 5, '0'))
                                    )
                                )
                                ELSE NULL
                            END,
                            NULLIF(cvp.notes, '')
                        ) as notes,
                        'DZD' as curr_code,
                        1.0 as rate
                    FROM ClientVersementPayments cvp
                    JOIN ClientVersements v ON v.id = cvp.versement_id
                    LEFT JOIN Clients c ON c.id = v.client_id
                    LEFT JOIN Sales s_linked ON s_linked.id = v.linked_sale_id
                    LEFT JOIN Sales s_source ON s_source.source_versement_id = v.id
                    WHERE cvp.payment_date BETWEEN %s AND %s
                      AND COALESCE(v.status, 'OPEN') NOT IN ('CANCELLED', 'ABANDONED')
                      AND (
                          GREATEST(COALESCE(cvp.amount_base, 0), COALESCE(cvp.amount, 0)) > 0.05
                          OR COALESCE(cvp.paid_weight, 0) > 0.005
                      )
                      AND COALESCE(cvp.source_type, '') <> 'CORRECTION'
                      AND COALESCE(cvp.payment_method, '') <> 'REVERSAL'
                      AND NOT EXISTS (
                          SELECT 1
                          FROM ClientVersementPayments cvp_reversal
                          WHERE cvp_reversal.versement_id = cvp.versement_id
                            AND cvp_reversal.source_type = 'CORRECTION'
                            AND cvp_reversal.payment_method = 'REVERSAL'
                            AND cvp_reversal.notes LIKE CONCAT('%REVERSAL_OF_CVP:', cvp.id, '%')
                          LIMIT 1
                      )

                    ORDER BY date DESC
                """, (d_from, d_to, d_from, d_to, d_from, d_to))
                
                versements = cursor.fetchall()
                total_versements_base = 0.0
                
                filtered_versements = []
                for v in versements:
                    v_client = v['client'] or "Client Passager"
                    if search_query and search_query not in v_client.lower():
                        continue
                    filtered_versements.append(v)
                
                self.table_versements.setRowCount(len(filtered_versements))
                
                for row, v in enumerate(filtered_versements):
                    amt = float(v['amount'] or 0)
                    code = v['curr_code']
                    rate = float(v['rate'])
                    paid_weight = float(v.get('paid_weight') or 0)
                    display_amt, base_equiv = _payment_amount_text(amt, code, rate, paid_weight)
                    total_versements_base += base_equiv
                    
                    date_str = v['date'].strftime("%Y-%m-%d %H:%M") if hasattr(v['date'], 'strftime') else str(v['date'])
                    
                    self.table_versements.setItem(row, 0, QTableWidgetItem(date_str))
                    self.table_versements.setItem(row, 1, QTableWidgetItem(v['client'] or "Client Passager"))
                    
                    amt_item = QTableWidgetItem(display_amt)
                    amt_item.setFont(font_bold)
                    amt_item.setForeground(QColor("#27ae60"))
                    amt_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    self.table_versements.setItem(row, 2, amt_item)
                    
                    type_str = _versement_type_label(v['type'])
                    type_item = QTableWidgetItem(type_str)
                    type_item.setFont(font_bold)
                    type_key = type_str.lower()
                    if "acompte" in type_key or "versement" in type_key:
                        type_item.setForeground(QColor("#e67e22"))
                    else:
                        type_item.setForeground(QColor("#2980b9"))
                    self.table_versements.setItem(row, 3, type_item)
                    
                    self.table_versements.setItem(row, 4, QTableWidgetItem(v['notes'] or ""))


                # --- تحديث واجهة الملخص بالأرقام ---
                self.lbl_tot_recette.setText(f"<b>🛒 Ventes (Factures)</b><br><span style='font-size:18px;'>{global_recette:,.2f} DA</span>")
                self.lbl_tot_versements.setText(f"<b>💵 Versements (Entrées)</b><br><span style='font-size:18px;'>{total_versements_base:,.2f} DA</span>")
                color_profit = "#117a65" if global_profit >= 0 else "#c0392b"
                self.lbl_tot_profit.setText(f"<b>📈 Bénéfice Brut</b><br><span style='font-size:18px; color:{color_profit};'>{global_profit:,.2f} DA</span>")
                vendeurs_text = " | ".join([f"{k}: {v:.2f}g" for k, v in vendeurs_stats.items()])
                if not vendeurs_text: vendeurs_text = "Aucune vente"
                self.lbl_tot_ps.setText(f"<b>📦 Poids Sorti (P.S)</b><br><span style='font-size:18px;'>{global_weight:.3f} g</span><br><span style='font-size:11px; color:#e67e22;'>👥 {vendeurs_text}</span>")
                self.lbl_tot_oc.setText(f"<b>⚖️ Or Cassé (O.C)</b><br><span style='font-size:18px;'>{tot_oc:.3f} g</span>")
                self.lbl_tot_tpe.setText(f"<b>💳 TPE (Cartes)</b><br><span style='font-size:18px;'>{tot_tpe:,.2f} DA</span>")
                self.lbl_tot_frais.setText(f"<b>📉 Total Frais</b><br><span style='font-size:18px;'>{tot_frais:,.2f} DA</span>")

        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"Erreur UI chargement données: {e}")

    def on_item_double_clicked(self, item, column):
        data = item.data(0, Qt.UserRole)
        
        if not data or data.get('type') != 'product':
            return
            
        prod_name = data.get('product_name', 'Inconnu')
        barcode = data.get('barcode', 'Non défini')
        category = data.get('category_name', 'Non définie')
        weight = float(data.get('sold_weight') or 0)
        price = float(data.get('sold_price') or 0)
        cost = float(data.get('cost_price') or data.get('total_cost') or data.get('initial_cost') or 0)
        profit = price - cost
        
        msg = QMessageBox(self)
        msg.setWindowTitle(f"Détails de l'article : {prod_name}")
        msg.setIcon(QMessageBox.Information)
        
        details_html = f"""
            <h3 style='color: #2980b9;'>Informations du Produit</h3>
            <table style='font-size: 13px; width: 100%;'>
                <tr><td><b>Code-barres :</b></td> <td style='color: #7f8c8d;'>{barcode}</td></tr>
                <tr><td><b>Article :</b></td> <td>{prod_name}</td></tr>
                <tr><td><b>Catégorie :</b></td> <td>{category}</td></tr>
                <tr><td colspan='2'><hr></td></tr>
                <tr><td><b>Poids Vendu :</b></td> <td style='color: #d35400;'><b>{weight:.3f} g</b></td></tr>
                <tr><td><b>Prix de Vente :</b></td> <td style='color: #27ae60;'><b>{price:,.2f} DA</b></td></tr>
                <tr><td><b>Coût de Revient :</b></td> <td>{cost:,.2f} DA</td></tr>
                <tr><td colspan='2'><hr></td></tr>
            </table>
            <p style='font-size: 14px; color: {"#27ae60" if profit >= 0 else "#c0392b"}'>
                <b>Bénéfice net sur cette pièce : {profit:,.2f} DA</b>
            </p>
        """
        
        msg.setText(details_html)
        msg.setStyleSheet("QLabel { min-width: 300px; }")
        msg.exec()
