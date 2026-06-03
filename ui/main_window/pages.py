import logging
import time

import qtawesome as qta
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QLabel, QMessageBox, QTabWidget

from ui.deferred_loading import SCHEDULED_REFRESH_PROP, has_deferred_initial_load, is_live_widget


PAGE_REFRESH_DELAY_MS = 70
PAGE_BUILD_DELAY_MS = 15
AUTO_REFRESH_MIN_INTERVAL_SECONDS = 3.0
LAST_AUTO_REFRESH_PROP = "_goldshop_last_auto_refresh_at"


class MainWindowPagesMixin:
    """Lazy page construction and deferred content refreshing."""

    def _init_placeholders(self):
        for index in range(15):
            label = QLabel(f"Chargement de la page {index}...")
            label.setAlignment(Qt.AlignCenter)
            self.content_area.addWidget(label)

    def _load_page(self, page_id):
        if page_id in self.loaded_pages:
            return self.loaded_pages[page_id]

        widget = None

        if page_id == 0:
            from ui.widgets.dashboard.dashboard_view import DashboardView

            widget = self._scope_widget(DashboardView(self.data_manager), "nav_dashboard", "Tableau de Bord")

        elif page_id == 1:
            tabs = QTabWidget()
            tabs.setStyleSheet("QTabBar::tab { height: 40px; width: 180px; font-weight: bold; font-size: 13px; }")
            inventory_tabs = {}

            if self.has_permission("tab_inv_list"):
                def make_inventory_list():
                    from ui.widgets.inventory.inventory_list import InventoryListTab

                    tab = InventoryListTab(self.data_manager)
                    inventory_tabs["list"] = tab
                    form = inventory_tabs.get("form")
                    if form is not None:
                        form.item_saved.connect(tab.reset_and_load)
                    return tab

                self._add_lazy_scoped_tab(tabs, make_inventory_list, "tab_inv_list", "Stock", qta.icon("fa5s.box-open"))

            if self.has_permission("tab_inv_form"):
                def make_inventory_form():
                    from ui.widgets.inventory.tabs_batches.tabs_batches import InventoryFormTab

                    tab = InventoryFormTab(self.data_manager)
                    inventory_tabs["form"] = tab
                    list_tab = inventory_tabs.get("list")
                    if list_tab is not None:
                        tab.item_saved.connect(list_tab.reset_and_load)
                    return tab

                self._add_lazy_scoped_tab(
                    tabs,
                    make_inventory_form,
                    "tab_inv_form",
                    "Ajouter Produit",
                    qta.icon("fa5s.plus-circle"),
                )

            widget = tabs if tabs.count() > 0 else None

        elif page_id == 2:
            from ui.widgets.sales.sales_view import SalesView

            widget = self._scope_widget(SalesView(self.data_manager, self.current_user), "nav_sales", "Point de Vente")

        elif page_id == 3:
            from ui.widgets.partners.clients_tab import ClientsTab
            from ui.widgets.partners.suppliers_view import SuppliersView

            tabs = QTabWidget()
            if self.has_permission("tab_clients"):
                self._add_lazy_scoped_tab(tabs, lambda: ClientsTab(self.data_manager), "tab_clients", "Clients")
            if self.has_permission("tab_suppliers"):
                self._add_lazy_scoped_tab(tabs, lambda: SuppliersView(self.data_manager), "tab_suppliers", "Fournisseurs")
            widget = tabs if tabs.count() > 0 else None

        elif page_id == 4:
            from ui.widgets.services.artisans_tab import ArtisansTab
            from ui.widgets.services.repairs_view import RepairsView

            tabs = QTabWidget()
            if self.has_permission("tab_repairs"):
                self._add_lazy_scoped_tab(tabs, lambda: RepairsView(self.data_manager), "tab_repairs", "Reparations")
            if self.has_permission("tab_artisans"):
                self._add_lazy_scoped_tab(tabs, lambda: ArtisansTab(self.data_manager), "tab_artisans", "Artisans")
            widget = tabs if tabs.count() > 0 else None

        elif page_id == 5:
            from ui.widgets.finance.cashbox_view import CashBoxView
            from ui.widgets.finance.expenses_view import ExpensesView
            from ui.widgets.finance.metal_pieces_view import MetalPiecesView
            from ui.widgets.finance.treasury_dashboard import TreasuryDashboard
            from ui.widgets.finance.treasury_operations_tab import TreasuryOperationsTab

            tabs = QTabWidget()
            if self.has_permission("finance_view"):
                self._add_lazy_scoped_tab(tabs, lambda: TreasuryDashboard(self.data_manager), "finance_view", "Vue d'ensemble")
            if self.has_permission("tab_treasury_ops"):
                self._add_lazy_scoped_tab(
                    tabs,
                    lambda: TreasuryOperationsTab(self.data_manager),
                    "tab_treasury_ops",
                    "Operations Rapides",
                )
            if self.has_permission("tab_cashbox"):
                self._add_lazy_scoped_tab(tabs, lambda: CashBoxView(self.data_manager), "tab_cashbox", "Journal de Caisse")
            if self.has_permission("tab_metal_pieces"):
                self._add_lazy_scoped_tab(tabs, lambda: MetalPiecesView(self.data_manager), "tab_metal_pieces", "Pieces & poids")
            if self.has_permission("tab_expenses"):
                self._add_lazy_scoped_tab(tabs, lambda: ExpensesView(self.data_manager), "tab_expenses", "Depenses")
            widget = tabs if tabs.count() > 0 else None

        elif page_id == 6:
            from ui.widgets.master_data.categories_tab import CategoriesTab
            from ui.widgets.master_data.currencies_tab import CurrenciesTab
            from ui.widgets.master_data.expense_categories_tab import ExpenseCategoriesTab
            from ui.widgets.master_data.invoice_notes_tab import InvoiceNotesTab
            from ui.widgets.master_data.locations_tab import LocationsTab
            from ui.widgets.master_data.metals_tab import MetalsTab
            from ui.widgets.master_data.product_names_tab import ProductNamesTab
            from ui.widgets.master_data.treasury_locations_tab import TreasuryLocationsTab

            tabs = QTabWidget()
            if self.has_permission("tab_metals"):
                self._add_lazy_scoped_tab(tabs, lambda: MetalsTab(self.data_manager), "tab_metals", "Types de Metaux")
            if self.has_permission("tab_categories"):
                self._add_lazy_scoped_tab(tabs, lambda: CategoriesTab(self.data_manager), "tab_categories", "Categories (Produits)")
            if self.has_permission("tab_product_names"):
                self._add_lazy_scoped_tab(
                    tabs,
                    lambda: ProductNamesTab(self.data_manager),
                    "tab_product_names",
                    "Designations (Noms)",
                )
            if self.has_permission("tab_locations"):
                self._add_lazy_scoped_tab(tabs, lambda: LocationsTab(self.data_manager), "tab_locations", "Emplacements (Stock)")
            if self.has_permission("tab_currencies"):
                self._add_lazy_scoped_tab(tabs, lambda: CurrenciesTab(self.data_manager), "tab_currencies", "Devises (Change)")
            if self.has_permission("tab_treasury_locs"):
                self._add_lazy_scoped_tab(
                    tabs,
                    lambda: TreasuryLocationsTab(self.data_manager),
                    "tab_treasury_locs",
                    "Coffres & Caisses",
                )
            if self.has_permission("tab_exp_cats"):
                self._add_lazy_scoped_tab(
                    tabs,
                    lambda: ExpenseCategoriesTab(self.data_manager),
                    "tab_exp_cats",
                    "Categories Depenses",
                )
            if self.has_permission("tab_invoice_notes"):
                self._add_lazy_scoped_tab(
                    tabs,
                    lambda: InvoiceNotesTab(self.data_manager),
                    "tab_invoice_notes",
                    "Notes Facture",
                )
            widget = tabs if tabs.count() > 0 else None

        elif page_id == 7:
            tabs = QTabWidget()
            tabs.setStyleSheet("QTabBar::tab { height: 40px; width: 160px; font-weight: bold; }")

            if self.has_permission("tab_config"):
                def make_settings_tab():
                    from ui.widgets.settings.settings_tab import SettingsTab

                    return SettingsTab(self.data_manager)

                self._add_lazy_scoped_tab(tabs, make_settings_tab, "tab_config", "Configuration", qta.icon("fa5s.cogs"))

            if self.has_permission("tab_users"):
                def make_users_tab():
                    from ui.widgets.settings.users_view import UsersManagementView

                    return UsersManagementView(self.data_manager)

                self._add_lazy_scoped_tab(tabs, make_users_tab, "tab_users", "Utilisateurs", qta.icon("fa5s.users-cog"))

            if self.has_permission("tab_system_logs") or self.has_permission("tab_config"):
                def make_system_logs_tab():
                    from ui.widgets.settings.system_logs_tab import SystemLogsTab

                    return SystemLogsTab(self.data_manager)

                self._add_lazy_scoped_tab(
                    tabs,
                    make_system_logs_tab,
                    "tab_system_logs",
                    "Logs Systeme",
                    qta.icon("fa5s.clipboard-list"),
                )

            widget = tabs if tabs.count() > 0 else None

        elif page_id == 8:
            from ui.widgets.reports.reports_view import ReportsView

            widget = self._scope_widget(ReportsView(self.data_manager), "nav_reports", "Rapports")

        elif page_id == 9:
            from ui.widgets.history.achievements_tab import AchievementsTab
            from ui.widgets.history.sales_history import SalesHistoryTab
            from ui.widgets.history.session_history import SessionHistoryTab

            tabs = QTabWidget()
            if self.has_permission("tab_hist_sessions"):
                self._add_lazy_scoped_tab(
                    tabs,
                    lambda: SessionHistoryTab(self.data_manager),
                    "tab_hist_sessions",
                    "Sessions & Caisse",
                    qta.icon("fa5s.cash-register"),
                )
            if self.has_permission("tab_hist_sales"):
                self._add_lazy_scoped_tab(
                    tabs,
                    lambda: SalesHistoryTab(self.data_manager),
                    "tab_hist_sales",
                    "Historique Ventes",
                    qta.icon("fa5s.shopping-cart"),
                )
            if self.has_permission("tab_hist_products"):
                self._add_lazy_scoped_tab(
                    tabs,
                    lambda: AchievementsTab(self.data_manager),
                    "tab_hist_products",
                    "Tableau des Realisations",
                    qta.icon("fa5s.barcode"),
                )
            widget = tabs if tabs.count() > 0 else None

        elif page_id == 10:
            from ui.tools.market_view import MarketView

            widget = self._scope_widget(MarketView(self.data_manager), "nav_market", "Marche")

        elif page_id == 11:
            from ui.widgets.payment.clients import ClientExcelTab

            can_correct_sales = self.current_user.get("role") == "Admin" or self.has_permission("act_sale_correction")
            widget = self._scope_widget(
                ClientExcelTab(
                    self.data_manager,
                    current_user=self.current_user,
                    can_correct_sales=can_correct_sales,
                ),
                "nav_versement",
                "Versements & Dettes",
            )

        elif page_id == 12:
            from ui.widgets.client_commands import ClientCommandsView

            widget = self._scope_widget(
                ClientCommandsView(self.data_manager),
                "nav_client_commands",
                "Commandes Client",
            )

        elif page_id == 13:
            from ui.widgets.inventory_count import InventoryCountView

            widget = self._scope_widget(
                InventoryCountView(self.data_manager, self.current_user),
                "nav_inventory_count",
                "Inventaire Physique",
            )

        elif page_id == 14:
            from ui.widgets.official_suppliers import OfficialSuppliersView

            widget = self._scope_widget(
                OfficialSuppliersView(self.data_manager, self.current_user),
                "nav_official_suppliers",
                "Fournisseurs Officiels",
            )

        if widget:
            page_scope = self._page_permission_key(page_id)
            if isinstance(widget, QTabWidget):
                self._apply_tab_layout(widget, page_scope)
            if page_scope:
                if self._automatic_auto_permissions_enabled():
                    self.auto_permissions.bind(widget, page_scope, self._page_permission_label(page_id))
                else:
                    self._scope_widget(widget, page_scope, self._page_permission_label(page_id))
            old_widget = self.content_area.widget(page_id)
            self.content_area.removeWidget(old_widget)
            self.content_area.insertWidget(page_id, widget)
            self.loaded_pages[page_id] = widget
            return widget

        return None

    def switch_page(self, page_id):
        required_perm = {
            0: "nav_dashboard",
            1: "nav_inventory",
            2: "nav_sales",
            3: "nav_partners",
            4: "nav_services",
            5: "nav_finance",
            6: "nav_data",
            7: "nav_settings",
            8: "nav_reports",
            9: "nav_history",
            10: "nav_market",
            11: "nav_versement",
            12: "nav_client_commands",
            13: "nav_inventory_count",
            14: "nav_official_suppliers",
        }.get(page_id)

        if required_perm and not self.has_permission(required_perm):
            QMessageBox.warning(self, "Accès refusé", "Vos autorisations ne vous permettent pas d'accéder à cette page.")
            return

        if page_id not in self.loaded_pages:
            self._pending_page_id = page_id
            self.content_area.setCurrentIndex(page_id)
            QTimer.singleShot(PAGE_BUILD_DELAY_MS, lambda pid=page_id: self._finish_switch_page(pid))
            return

        self._finish_switch_page(page_id)

    def _finish_switch_page(self, page_id):
        pending_page = getattr(self, "_pending_page_id", page_id)
        if page_id not in self.loaded_pages and pending_page != page_id:
            return

        try:
            widget = self._load_page(page_id)
            if widget:
                self._pending_page_id = None
                self.content_area.setCurrentIndex(page_id)
                self.trigger_refresh(widget)
            else:
                self._pending_page_id = None
                QMessageBox.warning(
                    self,
                    "Accès refusé",
                    "Vous n'êtes pas autorisé à consulter les onglets internes de cette section.",
                )
        except Exception as exc:
            self._pending_page_id = None
            QMessageBox.critical(self, "Erreur", f"Erreur lors du chargement de la page {page_id}:\n{exc}")
            logging.error("Page Load Error: %s", exc, exc_info=True)

    def trigger_refresh(self, widget):
        if not widget:
            return

        if isinstance(widget, QTabWidget):
            self._ensure_lazy_tab_loaded(widget)
            current_tab = widget.currentWidget()
            self.trigger_refresh(current_tab)

            if not getattr(widget, "_refresh_connected", False):
                widget.currentChanged.connect(
                    lambda index, tabs=widget: self.trigger_refresh(self._ensure_lazy_tab_loaded(tabs, index))
                )
                widget._refresh_connected = True
            return

        method_name, _method = self._refresh_method_for(widget)
        if method_name:
            self._schedule_refresh(widget, method_name)

    def _refresh_method_for(self, widget):
        refresh_methods = [
            "refresh_data",
            "refresh_all_data",
            "load_data",
            "reset_and_load",
            "load_inventory_data",
            "refresh_dashboard",
            "generate_report",
        ]
        for method_name in refresh_methods:
            if hasattr(widget, method_name):
                method = getattr(widget, method_name)
                if callable(method):
                    return method_name, method
        return None, None

    def _schedule_refresh(self, widget, method_name):
        if not is_live_widget(widget) or has_deferred_initial_load(widget):
            return
        if widget.property(SCHEDULED_REFRESH_PROP):
            return
        try:
            last_refresh = float(widget.property(LAST_AUTO_REFRESH_PROP) or 0.0)
        except (TypeError, ValueError):
            last_refresh = 0.0
        if last_refresh and (time.monotonic() - last_refresh) < AUTO_REFRESH_MIN_INTERVAL_SECONDS:
            return

        widget.setProperty(SCHEDULED_REFRESH_PROP, True)
        QTimer.singleShot(
            PAGE_REFRESH_DELAY_MS,
            lambda current_widget=widget, name=method_name: self._run_scheduled_refresh(current_widget, name),
        )

    def _run_scheduled_refresh(self, widget, method_name):
        if not is_live_widget(widget):
            return

        widget.setProperty(SCHEDULED_REFRESH_PROP, False)
        if has_deferred_initial_load(widget):
            return

        method = getattr(widget, method_name, None)
        if not callable(method):
            return

        try:
            if method_name == "reset_and_load" and hasattr(widget, "load_combos"):
                widget.load_combos()
            method()
            widget.setProperty(LAST_AUTO_REFRESH_PROP, time.monotonic())
        except RuntimeError:
            return
        except Exception as exc:
            logging.error("Deferred page refresh failed for %s: %s", method_name, exc, exc_info=True)
        finally:
            if (
                hasattr(self, "auto_permissions")
                and self._automatic_auto_permissions_enabled()
                and is_live_widget(widget)
            ):
                QTimer.singleShot(0, lambda current_widget=widget: self.auto_permissions.scan_if_needed(current_widget))
