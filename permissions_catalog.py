"""Central hierarchical permission catalog.

The application still stores permissions as a flat JSON list of leaf keys.
This catalog only defines how those keys are grouped and displayed.
"""


PERMISSION_TREE = [
    {
        "id": "navigation",
        "label": "Navigation principale",
        "icon": "fa5s.bars",
        "children": [
            {"key": "nav_dashboard", "label": "Tableau de bord", "icon": "fa5s.chart-line"},
            {"key": "nav_inventory", "label": "Stock", "icon": "fa5s.ring"},
            {"key": "nav_sales", "label": "Ventes et POS", "icon": "fa5s.cash-register"},
            {"key": "nav_pos", "label": "POS (compatibilite)", "icon": "fa5s.cash-register"},
            {"key": "nav_versement", "label": "Versements et dettes", "icon": "fa5s.hand-holding-usd"},
            {"key": "nav_partners", "label": "Partenaires", "icon": "fa5s.users"},
            {"key": "nav_services", "label": "Atelier et services", "icon": "fa5s.tools"},
            {"key": "nav_finance", "label": "Finance et caisse", "icon": "fa5s.wallet"},
            {"key": "nav_reports", "label": "Rapports", "icon": "fa5s.chart-pie"},
            {"key": "nav_history", "label": "Historique", "icon": "fa5s.history"},
            {"key": "nav_data", "label": "Donnees de base", "icon": "fa5s.database"},
            {"key": "nav_market", "label": "Marche", "icon": "fa5s.chart-line"},
            {"key": "nav_settings", "label": "Parametres", "icon": "fa5s.cog"},
        ],
    },
    {
        "id": "tools",
        "label": "Outils rapides",
        "icon": "fa5s.tools",
        "children": [
            {"key": "tool_calculator", "label": "Calculatrice or", "icon": "fa5s.calculator"},
            {"key": "tool_audit", "label": "Controle caisse", "icon": "fa5s.clipboard-check"},
            {"key": "tool_zakat", "label": "Calculateur zakat", "icon": "fa5s.balance-scale"},
            {"key": "tool_market_prices", "label": "Marche et devises", "icon": "fa5s.chart-line"},
        ],
    },
    {
        "id": "inventory",
        "label": "Stock",
        "icon": "fa5s.boxes",
        "children": [
            {
                "id": "inventory_tabs",
                "label": "Onglets",
                "icon": "fa5s.folder",
                "children": [
                    {"key": "tab_inv_list", "label": "Liste du stock", "icon": "fa5s.box-open"},
                    {"key": "tab_inv_form", "label": "Ajouter produit", "icon": "fa5s.plus-circle"},
                ],
            },
            {
                "id": "inventory_actions",
                "label": "Actions",
                "icon": "fa5s.check-circle",
                "children": [
                    {"key": "inventory_view", "label": "Consulter le stock", "icon": "fa5s.eye"},
                    {"key": "act_inv_add", "label": "Ajouter", "icon": "fa5s.plus"},
                    {"key": "act_inv_edit", "label": "Modifier", "icon": "fa5s.edit"},
                    {"key": "act_inv_delete", "label": "Supprimer", "icon": "fa5s.trash"},
                    {"key": "act_inv_print", "label": "Imprimer etiquettes", "icon": "fa5s.print"},
                    {"key": "act_inv_cost", "label": "Voir/gerer les couts", "icon": "fa5s.coins"},
                ],
            },
        ],
    },
    {
        "id": "sales",
        "label": "Ventes, POS et versements",
        "icon": "fa5s.cash-register",
        "children": [
            {"key": "sales_view", "label": "Consulter les ventes", "icon": "fa5s.shopping-cart"},
            {"key": "act_session_open", "label": "Ouvrir session caisse", "icon": "fa5s.play"},
            {"key": "act_session_close", "label": "Fermer session caisse", "icon": "fa5s.stop"},
            {"key": "act_pos_discount", "label": "Remises POS", "icon": "fa5s.percent"},
            {"key": "act_pos_cancel", "label": "Annuler operation POS", "icon": "fa5s.times-circle"},
            {"key": "act_sale_correction", "label": "Correction avancee des ventes", "icon": "fa5s.user-shield"},
        ],
    },
    {
        "id": "partners",
        "label": "Clients, fournisseurs et artisans",
        "icon": "fa5s.users",
        "children": [
            {"key": "tab_clients", "label": "Onglet clients", "icon": "fa5s.user"},
            {"key": "tab_suppliers", "label": "Onglet fournisseurs", "icon": "fa5s.truck"},
            {"key": "act_client_manage", "label": "Gerer clients", "icon": "fa5s.user-cog"},
            {"key": "act_client_add", "label": "Ajouter client", "icon": "fa5s.user-plus"},
            {"key": "act_client_edit", "label": "Modifier client", "icon": "fa5s.user-edit"},
            {"key": "act_client_delete", "label": "Supprimer client", "icon": "fa5s.user-minus"},
            {"key": "act_sup_manage", "label": "Gerer fournisseurs", "icon": "fa5s.truck"},
            {"key": "act_sup_add", "label": "Ajouter fournisseur", "icon": "fa5s.plus"},
            {"key": "act_sup_edit", "label": "Modifier fournisseur", "icon": "fa5s.edit"},
            {"key": "act_sup_delete", "label": "Supprimer fournisseur", "icon": "fa5s.trash"},
        ],
    },
    {
        "id": "services",
        "label": "Atelier et services",
        "icon": "fa5s.tools",
        "children": [
            {"key": "tab_repairs", "label": "Reparations", "icon": "fa5s.wrench"},
            {"key": "tab_artisans", "label": "Artisans", "icon": "fa5s.hammer"},
            {"key": "act_repair_manage", "label": "Gerer reparations", "icon": "fa5s.tools"},
            {"key": "act_repair_add", "label": "Ajouter reparation", "icon": "fa5s.plus"},
            {"key": "act_repair_update", "label": "Mettre a jour reparation", "icon": "fa5s.edit"},
            {"key": "act_artisan_manage", "label": "Gerer artisans", "icon": "fa5s.user-cog"},
            {"key": "act_artisan_pay", "label": "Paiement artisan", "icon": "fa5s.hand-holding-usd"},
        ],
    },
    {
        "id": "finance",
        "label": "Finance et caisse",
        "icon": "fa5s.wallet",
        "children": [
            {"key": "finance_view", "label": "Vue financiere generale", "icon": "fa5s.chart-bar"},
            {"key": "tab_treasury", "label": "Tresorerie (compatibilite)", "icon": "fa5s.university"},
            {"key": "tab_treasury_ops", "label": "Operations rapides", "icon": "fa5s.bolt"},
            {"key": "tab_cashbox", "label": "Registre de caisse", "icon": "fa5s.cash-register"},
            {"key": "tab_expenses", "label": "Depenses", "icon": "fa5s.receipt"},
            {"key": "act_cash_manage", "label": "Gerer caisse", "icon": "fa5s.wallet"},
            {"key": "act_cash_transfer", "label": "Transferts caisse/coffre", "icon": "fa5s.exchange-alt"},
            {"key": "act_expense_manage", "label": "Gerer depenses", "icon": "fa5s.receipt"},
            {"key": "act_expense_add", "label": "Ajouter depense", "icon": "fa5s.plus"},
            {"key": "act_expense_delete", "label": "Supprimer depense", "icon": "fa5s.trash"},
        ],
    },
    {
        "id": "data",
        "label": "Donnees de base",
        "icon": "fa5s.database",
        "children": [
            {"key": "tab_metals", "label": "Types de metaux", "icon": "fa5s.gem"},
            {"key": "tab_categories", "label": "Categories", "icon": "fa5s.tags"},
            {"key": "tab_product_names", "label": "Designations", "icon": "fa5s.list"},
            {"key": "tab_invoice_notes", "label": "Notes facture", "icon": "fa5s.sticky-note"},
            {"key": "tab_locations", "label": "Emplacements stock", "icon": "fa5s.map-marker-alt"},
            {"key": "tab_currencies", "label": "Devises", "icon": "fa5s.coins"},
            {"key": "tab_treasury_locs", "label": "Coffres et caisses", "icon": "fa5s.university"},
            {"key": "tab_exp_cats", "label": "Categories depenses", "icon": "fa5s.folder"},
            {"key": "act_master_manage", "label": "Gerer donnees de base", "icon": "fa5s.database"},
            {"key": "act_master_edit", "label": "Modifier donnees de base", "icon": "fa5s.edit"},
            {"key": "act_sys_settings", "label": "Parametres systeme", "icon": "fa5s.sliders-h"},
        ],
    },
    {
        "id": "reports_history",
        "label": "Rapports et historique",
        "icon": "fa5s.history",
        "children": [
            {"key": "dashboard_view", "label": "Voir statistiques dashboard", "icon": "fa5s.chart-line"},
            {"key": "act_view_stats", "label": "Voir statistiques", "icon": "fa5s.chart-area"},
            {"key": "act_report_export", "label": "Exporter rapports", "icon": "fa5s.file-export"},
            {"key": "act_hist_view", "label": "Voir historique", "icon": "fa5s.history"},
            {"key": "tab_hist_sessions", "label": "Historique sessions", "icon": "fa5s.cash-register"},
            {"key": "tab_hist_sales", "label": "Historique ventes", "icon": "fa5s.shopping-cart"},
            {"key": "tab_hist_products", "label": "Historique produits", "icon": "fa5s.barcode"},
        ],
    },
    {
        "id": "settings",
        "label": "Parametres et utilisateurs",
        "icon": "fa5s.cogs",
        "children": [
            {"key": "tab_config", "label": "Configuration", "icon": "fa5s.sliders-h"},
            {"key": "tab_users", "label": "Utilisateurs et permissions", "icon": "fa5s.users-cog"},
            {"key": "tab_system_logs", "label": "Logs systeme", "icon": "fa5s.clipboard-list"},
            {"key": "act_user_manage", "label": "Gerer utilisateurs", "icon": "fa5s.user-shield"},
        ],
    },
    {
        "id": "legacy_views",
        "label": "Compatibilite anciens acces",
        "icon": "fa5s.link",
        "children": [
            {"key": "nav_data_view", "label": "Ancien acces donnees", "icon": "fa5s.link"},
            {"key": "nav_reports_view", "label": "Ancien acces rapports", "icon": "fa5s.link"},
            {"key": "nav_history_view", "label": "Ancien acces historique", "icon": "fa5s.link"},
            {"key": "nav_market_view", "label": "Ancien acces marche", "icon": "fa5s.link"},
        ],
    },
]


def iter_permission_nodes(nodes=None):
    """Yield every node in depth-first order."""
    for node in nodes or PERMISSION_TREE:
        yield node
        children = node.get("children") or []
        if children:
            yield from iter_permission_nodes(children)


def flatten_permission_keys(nodes=None):
    """Return unique leaf permission keys in tree order."""
    seen = set()
    keys = []
    for node in iter_permission_nodes(nodes):
        key = node.get("key")
        if key and key not in seen:
            seen.add(key)
            keys.append(key)
    return keys


ALL_PERMISSION_KEYS = flatten_permission_keys()
