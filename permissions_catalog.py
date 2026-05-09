"""Central hierarchical permission catalog.

Permissions are stored as a flat JSON list, but edited as a tree:
sidebar access -> page tabs -> actions inside each tab.
"""


PERMISSION_TREE = [
    {
        "key": "nav_dashboard",
        "label": "Tableau de bord",
        "icon": "fa5s.chart-line",
        "children": [
            {"key": "dashboard_view", "label": "Voir le tableau de bord", "icon": "fa5s.eye"},
            {"key": "act_view_stats", "label": "Voir les statistiques", "icon": "fa5s.chart-area"},
        ],
    },
    {
        "key": "nav_inventory",
        "label": "Stock",
        "icon": "fa5s.ring",
        "children": [
            {
                "key": "tab_inv_list",
                "label": "Tab: Liste du stock",
                "icon": "fa5s.box-open",
                "children": [
                    {"key": "inventory_view", "label": "Consulter les produits", "icon": "fa5s.eye"},
                    {"key": "act_inv_edit", "label": "Modifier un produit", "icon": "fa5s.edit"},
                    {"key": "act_inv_delete", "label": "Supprimer un produit", "icon": "fa5s.trash"},
                    {"key": "act_inv_print", "label": "Imprimer etiquettes", "icon": "fa5s.print"},
                    {"key": "act_inv_cost", "label": "Voir les couts", "icon": "fa5s.coins"},
                ],
            },
            {
                "key": "tab_inv_form",
                "label": "Tab: Ajouter produit",
                "icon": "fa5s.plus-circle",
                "children": [
                    {"key": "act_inv_add", "label": "Creer produit", "icon": "fa5s.plus"},
                ],
            },
        ],
    },
    {
        "key": "nav_sales",
        "label": "Point de vente",
        "icon": "fa5s.cash-register",
        "children": [
            {
                "id": "sales_session",
                "label": "Session de caisse",
                "icon": "fa5s.play",
                "children": [
                    {"key": "act_session_open", "label": "Ouvrir une session", "icon": "fa5s.play"},
                    {"key": "act_session_close", "label": "Fermer une session", "icon": "fa5s.stop"},
                ],
            },
            {
                "id": "sales_pos",
                "label": "Ecran POS",
                "icon": "fa5s.cash-register",
                "children": [
                    {"key": "nav_pos", "label": "Acces POS (compatibilite)", "icon": "fa5s.cash-register"},
                    {"key": "sales_view", "label": "Consulter les ventes", "icon": "fa5s.shopping-cart"},
                    {"key": "act_pos_discount", "label": "Appliquer une remise", "icon": "fa5s.percent"},
                    {"key": "act_pos_cancel", "label": "Annuler une operation", "icon": "fa5s.times-circle"},
                ],
            },
        ],
    },
    {
        "key": "nav_versement",
        "label": "Versements et dettes",
        "icon": "fa5s.hand-holding-usd",
        "children": [
            {
                "id": "versements_clients",
                "label": "Gestion des versements",
                "icon": "fa5s.hand-holding-usd",
                "children": [
                    {"key": "act_sale_correction", "label": "Correction avancee des ventes", "icon": "fa5s.user-shield"},
                ],
            },
        ],
    },
    {
        "key": "nav_partners",
        "label": "Partenaires",
        "icon": "fa5s.users",
        "children": [
            {
                "key": "tab_clients",
                "label": "Tab: Clients",
                "icon": "fa5s.user",
                "children": [
                    {"key": "act_client_manage", "label": "Gerer clients", "icon": "fa5s.user-cog"},
                    {"key": "act_client_add", "label": "Ajouter client", "icon": "fa5s.user-plus"},
                    {"key": "act_client_edit", "label": "Modifier client", "icon": "fa5s.user-edit"},
                    {"key": "act_client_delete", "label": "Supprimer client", "icon": "fa5s.user-minus"},
                ],
            },
            {
                "key": "tab_suppliers",
                "label": "Tab: Fournisseurs et artisans",
                "icon": "fa5s.truck",
                "children": [
                    {"key": "act_sup_manage", "label": "Gerer fournisseurs", "icon": "fa5s.truck"},
                    {"key": "act_sup_add", "label": "Ajouter fournisseur", "icon": "fa5s.plus"},
                    {"key": "act_sup_edit", "label": "Modifier fournisseur", "icon": "fa5s.edit"},
                    {"key": "act_sup_delete", "label": "Supprimer fournisseur", "icon": "fa5s.trash"},
                ],
            },
        ],
    },
    {
        "key": "nav_services",
        "label": "Atelier",
        "icon": "fa5s.tools",
        "children": [
            {
                "key": "tab_repairs",
                "label": "Tab: Reparations",
                "icon": "fa5s.wrench",
                "children": [
                    {"key": "act_repair_manage", "label": "Gerer reparations", "icon": "fa5s.tools"},
                    {"key": "act_repair_add", "label": "Ajouter reparation", "icon": "fa5s.plus"},
                    {"key": "act_repair_update", "label": "Mettre a jour reparation", "icon": "fa5s.edit"},
                ],
            },
            {
                "key": "tab_artisans",
                "label": "Tab: Artisans",
                "icon": "fa5s.hammer",
                "children": [
                    {"key": "act_artisan_manage", "label": "Gerer artisans", "icon": "fa5s.user-cog"},
                    {"key": "act_artisan_pay", "label": "Paiement artisan", "icon": "fa5s.hand-holding-usd"},
                ],
            },
        ],
    },
    {
        "key": "nav_finance",
        "label": "Finance",
        "icon": "fa5s.wallet",
        "children": [
            {"key": "finance_view", "label": "Tab: Resume financier", "icon": "fa5s.chart-bar"},
            {"key": "tab_treasury", "label": "Tab: Tresorerie (compatibilite)", "icon": "fa5s.university"},
            {
                "key": "tab_treasury_ops",
                "label": "Tab: Operations rapides",
                "icon": "fa5s.bolt",
                "children": [
                    {"key": "act_cash_transfer", "label": "Transferts caisse/coffre", "icon": "fa5s.exchange-alt"},
                ],
            },
            {
                "key": "tab_cashbox",
                "label": "Tab: Registre de caisse",
                "icon": "fa5s.cash-register",
                "children": [
                    {"key": "act_cash_manage", "label": "Gerer caisse", "icon": "fa5s.wallet"},
                ],
            },
            {
                "key": "tab_expenses",
                "label": "Tab: Depenses",
                "icon": "fa5s.receipt",
                "children": [
                    {"key": "act_expense_manage", "label": "Gerer depenses", "icon": "fa5s.receipt"},
                    {"key": "act_expense_add", "label": "Ajouter depense", "icon": "fa5s.plus"},
                    {"key": "act_expense_delete", "label": "Supprimer depense", "icon": "fa5s.trash"},
                ],
            },
        ],
    },
    {
        "key": "nav_reports",
        "label": "Rapports",
        "icon": "fa5s.chart-pie",
        "children": [
            {"key": "nav_reports_view", "label": "Acces rapports (compatibilite)", "icon": "fa5s.link"},
            {"key": "act_report_export", "label": "Exporter rapports", "icon": "fa5s.file-export"},
        ],
    },
    {
        "key": "nav_history",
        "label": "Historique",
        "icon": "fa5s.history",
        "children": [
            {"key": "nav_history_view", "label": "Acces historique (compatibilite)", "icon": "fa5s.link"},
            {
                "key": "tab_hist_sessions",
                "label": "Tab: Sessions et caisse",
                "icon": "fa5s.cash-register",
                "children": [
                    {"key": "act_hist_view", "label": "Consulter historique", "icon": "fa5s.eye"},
                ],
            },
            {"key": "tab_hist_sales", "label": "Tab: Historique ventes", "icon": "fa5s.shopping-cart"},
            {"key": "tab_hist_products", "label": "Tab: Historique produits", "icon": "fa5s.barcode"},
        ],
    },
    {
        "key": "nav_data",
        "label": "Donnees de base",
        "icon": "fa5s.database",
        "children": [
            {"key": "nav_data_view", "label": "Acces donnees (compatibilite)", "icon": "fa5s.link"},
            {"key": "tab_metals", "label": "Tab: Types de metaux", "icon": "fa5s.gem"},
            {"key": "tab_categories", "label": "Tab: Categories", "icon": "fa5s.tags"},
            {"key": "tab_product_names", "label": "Tab: Designations", "icon": "fa5s.list"},
            {"key": "tab_invoice_notes", "label": "Tab: Notes facture", "icon": "fa5s.sticky-note"},
            {"key": "tab_locations", "label": "Tab: Emplacements stock", "icon": "fa5s.map-marker-alt"},
            {"key": "tab_currencies", "label": "Tab: Devises", "icon": "fa5s.coins"},
            {"key": "tab_treasury_locs", "label": "Tab: Coffres et caisses", "icon": "fa5s.university"},
            {"key": "tab_exp_cats", "label": "Tab: Categories depenses", "icon": "fa5s.folder"},
            {
                "id": "data_actions",
                "label": "Actions communes",
                "icon": "fa5s.check-circle",
                "children": [
                    {"key": "act_master_manage", "label": "Gerer donnees de base", "icon": "fa5s.database"},
                    {"key": "act_master_edit", "label": "Modifier donnees de base", "icon": "fa5s.edit"},
                ],
            },
        ],
    },
    {
        "key": "nav_market",
        "label": "Marche",
        "icon": "fa5s.chart-line",
        "children": [
            {"key": "nav_market_view", "label": "Acces marche (compatibilite)", "icon": "fa5s.link"},
        ],
    },
    {
        "id": "footer_tools",
        "label": "Bouton Outils",
        "icon": "fa5s.toolbox",
        "children": [
            {"key": "tool_calculator", "label": "Calculatrice or", "icon": "fa5s.calculator"},
            {"key": "tool_audit", "label": "Controle caisse", "icon": "fa5s.clipboard-check"},
            {"key": "tool_zakat", "label": "Calculateur zakat", "icon": "fa5s.balance-scale"},
            {"key": "tool_market_prices", "label": "Marche et devises", "icon": "fa5s.chart-line"},
        ],
    },
    {
        "key": "nav_settings",
        "label": "Parametres",
        "icon": "fa5s.cog",
        "children": [
            {
                "key": "tab_config",
                "label": "Tab: Configuration",
                "icon": "fa5s.sliders-h",
                "children": [
                    {"key": "act_sys_settings", "label": "Modifier parametres systeme", "icon": "fa5s.sliders-h"},
                ],
            },
            {
                "key": "tab_users",
                "label": "Tab: Utilisateurs",
                "icon": "fa5s.users-cog",
                "children": [
                    {"key": "act_user_manage", "label": "Gerer utilisateurs", "icon": "fa5s.user-shield"},
                ],
            },
            {"key": "tab_system_logs", "label": "Tab: Logs systeme", "icon": "fa5s.clipboard-list"},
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
    """Return unique permission keys in tree order."""
    seen = set()
    keys = []
    for node in iter_permission_nodes(nodes):
        key = node.get("key")
        if key and key not in seen:
            seen.add(key)
            keys.append(key)
    return keys


def build_permission_parent_map(nodes=None, parent_keys=None, parent_map=None):
    """Map every key to its keyed ancestors from root to parent."""
    if parent_keys is None:
        parent_keys = []
    if parent_map is None:
        parent_map = {}
    for node in nodes or PERMISSION_TREE:
        key = node.get("key")
        if key:
            parent_map[key] = list(parent_keys)

        next_parents = parent_keys + ([key] if key else [])
        children = node.get("children") or []
        if children:
            build_permission_parent_map(children, next_parents, parent_map)
    return parent_map


def expand_permission_keys(permission_keys):
    """Return permissions plus their keyed parents in stable tree order."""
    raw_keys = list(permission_keys or [])
    selected = set(raw_keys)
    for key in list(selected):
        selected.update(PERMISSION_PARENT_KEYS.get(key, []))

    ordered = [key for key in ALL_PERMISSION_KEYS if key in selected]
    seen = set(ordered)
    for key in raw_keys:
        if key not in seen:
            ordered.append(key)
            seen.add(key)
    return ordered


ALL_PERMISSION_KEYS = flatten_permission_keys()
PERMISSION_PARENT_KEYS = build_permission_parent_map()
