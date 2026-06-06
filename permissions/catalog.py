"""Central hierarchical permission catalog.

Permissions are stored as a flat JSON list, but edited as a tree:
sidebar access -> page tabs -> actions inside each tab.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path


AUTO_PERMISSIONS_ENV = "GOLDSHOP_AUTO_PERMISSIONS_REGISTRY"
AUTO_PERMISSIONS_REGISTRY = Path("runtime") / "auto_permissions_registry.json"
_STATIC_PERMISSION_KEYS_CACHE = None
_STATIC_PERMISSION_KEY_SET_CACHE = None
_AUTO_PERMISSION_ITEMS_CACHE = {}
_PERMISSION_SNAPSHOT_CACHE = {}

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
                    {"key": "versement_view", "label": "Consulter details versements", "icon": "fa5s.eye"},
                    {"key": "act_versement_add", "label": "Ajouter paiement ou versement", "icon": "fa5s.plus-circle"},
                    {"key": "act_versement_print", "label": "Imprimer Bon de Versement", "icon": "fa5s.print"},
                    {"key": "act_versement_create_facture", "label": "Creer facture depuis versement complet", "icon": "fa5s.file-invoice"},
                    {"key": "act_versement_reverse_payment", "label": "Annuler paiement de versement", "icon": "fa5s.undo-alt"},
                    {"key": "act_versement_regularise_facture", "label": "Regulariser facture liee au versement", "icon": "fa5s.unlink"},
                    {"key": "act_versement_withdraw_free", "label": "Retirer versement libre", "icon": "fa5s.wallet"},
                    {"key": "act_sale_correction", "label": "Correction avancee des ventes", "icon": "fa5s.user-shield"},
                ],
            },
        ],
    },
    {
        "key": "nav_client_commands",
        "label": "Commandes client",
        "icon": "fa5s.clipboard-list",
        "children": [
            {"key": "client_command_view", "label": "Consulter commandes client", "icon": "fa5s.eye"},
            {"key": "client_command_create", "label": "Creer commande client", "icon": "fa5s.plus-circle"},
            {"key": "client_command_payment", "label": "Ajouter paiement commande", "icon": "fa5s.hand-holding-usd"},
            {"key": "client_command_update", "label": "Changer etat commande", "icon": "fa5s.edit"},
            {"key": "client_command_inventory", "label": "Creer produit stock depuis commande", "icon": "fa5s.box-open"},
            {"key": "client_command_cancel", "label": "Annuler commande client", "icon": "fa5s.times-circle"},
        ],
    },
    {
        "key": "nav_inventory_count",
        "label": "Inventaire physique",
        "icon": "fa5s.tasks",
        "children": [
            {"key": "inventory_count_view", "label": "Consulter inventaires physiques", "icon": "fa5s.eye"},
            {"key": "inventory_count_create", "label": "Creer session inventaire", "icon": "fa5s.plus-circle"},
            {"key": "inventory_count_count", "label": "Compter articles", "icon": "fa5s.barcode"},
            {"key": "inventory_count_status", "label": "Changer etat session inventaire", "icon": "fa5s.exchange-alt"},
            {"key": "inventory_count_extra", "label": "Declarer element en trop", "icon": "fa5s.plus-square"},
            {"key": "inventory_count_review", "label": "Mettre en revue inventaire", "icon": "fa5s.tasks"},
            {"key": "inventory_count_close", "label": "Cloturer ou annuler inventaire", "icon": "fa5s.check-circle"},
            {"key": "inventory_count_adjust", "label": "Appliquer corrections stock", "icon": "fa5s.tools"},
            {"key": "inventory_count_delete", "label": "Supprimer brouillon inventaire", "icon": "fa5s.trash"},
        ],
    },
    {
        "key": "nav_official_suppliers",
        "label": "Fournisseurs officiels",
        "icon": "fa5s.file-contract",
        "children": [
            {"key": "official_supplier_view", "label": "Consulter fournisseurs officiels", "icon": "fa5s.eye"},
            {"key": "official_supplier_create", "label": "Creer fournisseur officiel", "icon": "fa5s.plus-circle"},
            {"key": "official_supplier_update", "label": "Modifier fournisseur officiel", "icon": "fa5s.edit"},
            {"key": "official_supplier_operation_create", "label": "Creer entree ou sortie officielle", "icon": "fa5s.exchange-alt"},
            {"key": "official_supplier_operation_update", "label": "Modifier operation officielle", "icon": "fa5s.pen"},
            {"key": "official_supplier_operation_delete", "label": "Supprimer operation officielle", "icon": "fa5s.trash"},
            {"key": "official_supplier_summary", "label": "Consulter synthese officielle", "icon": "fa5s.chart-pie"},
            {"key": "official_supplier_import", "label": "Importer registre officiel Excel", "icon": "fa5s.file-excel"},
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
                    {"key": "client_credit_create", "label": "Creer credit client", "icon": "fa5s.plus-circle"},
                    {"key": "client_credit_update", "label": "Modifier credit client brouillon", "icon": "fa5s.edit"},
                    {"key": "client_credit_publish", "label": "Publier credit client", "icon": "fa5s.upload"},
                    {"key": "legacy_credit_reverse", "label": "Contrepasser credit ancien", "icon": "fa5s.undo"},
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
                    {"key": "supplier_operation_create", "label": "Creer / publier un bon fournisseur", "icon": "fa5s.file-invoice"},
                    {"key": "supplier_payment_post", "label": "Comptabiliser un paiement fournisseur", "icon": "fa5s.hand-holding-usd"},
                    {"key": "supplier_statement_view", "label": "Consulter releves fournisseurs", "icon": "fa5s.eye"},
                    {"key": "supplier_statement_export", "label": "Exporter releves fournisseurs", "icon": "fa5s.file-export"},
                    {"key": "supplier_import_stage", "label": "Mettre en attente un import fournisseur", "icon": "fa5s.file-import"},
                    {"key": "supplier_import_publish", "label": "Publier un import fournisseur rapproche", "icon": "fa5s.check-circle"},
                    {"key": "supplier_reconciliation_override", "label": "Forcer un ecart de rapprochement fournisseur", "icon": "fa5s.exclamation-triangle"},
                    {"key": "supplier_operation_reverse", "label": "Annuler par contrepassation un bon fournisseur", "icon": "fa5s.undo"},
                    {"key": "supplier_credit_create", "label": "Creer credit fournisseur", "icon": "fa5s.plus-circle"},
                    {"key": "supplier_credit_update", "label": "Modifier credit fournisseur brouillon", "icon": "fa5s.edit"},
                    {"key": "supplier_credit_publish", "label": "Publier credit fournisseur", "icon": "fa5s.upload"},
                    {"key": "act_sup_legacy_import", "label": "Importer ancien registre (revue)", "icon": "fa5s.file-import"},
                    {"key": "act_sup_legacy_publish", "label": "Publier import fournisseur rapproche", "icon": "fa5s.check-circle"},
                    {"key": "act_sup_legacy_override", "label": "Forcer ecart import fournisseur", "icon": "fa5s.exclamation-triangle"},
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
                "key": "tab_metal_pieces",
                "label": "Tab: Pieces et poids metal",
                "icon": "fa5s.coins",
                "children": [
                    {"key": "act_metal_piece_manage", "label": "Gerer pieces et poids metal", "icon": "fa5s.coins"},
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
        "key": "footer_account",
        "label": "Bouton Compte",
        "icon": "fa5s.user-circle",
        "children": [
            {"key": "act_account_switch", "label": "Changer de compte", "icon": "fa5s.user-friends"},
            {"key": "act_account_logout", "label": "Deconnexion reelle", "icon": "fa5s.sign-out-alt"},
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


def get_auto_permissions_registry_path():
    """Return the JSON path used by runtime button permission discovery."""
    return Path(os.environ.get(AUTO_PERMISSIONS_ENV, AUTO_PERMISSIONS_REGISTRY))


def invalidate_permission_catalog_cache():
    """Clear cached permission trees after the runtime registry changes."""
    _AUTO_PERMISSION_ITEMS_CACHE.clear()
    _PERMISSION_SNAPSHOT_CACHE.clear()


def _auto_permissions_cache_token(path=None):
    path = Path(path) if path else get_auto_permissions_registry_path()
    try:
        stat = path.stat()
        return str(path), stat.st_mtime_ns, stat.st_size
    except OSError:
        return str(path), None, None


def _normalise_legacy_auto_key(key):
    key = str(key or "").strip()
    while key.startswith("auto.auto."):
        key = "auto." + key[len("auto.auto."):]
    return key


def _normalise_auto_item(item, fallback_key=""):
    item = dict(item or {})
    key = _normalise_legacy_auto_key(item.get("key") or fallback_key)
    if not key:
        return item

    original_key = str(item.get("key") or fallback_key or "").strip()
    item["key"] = key

    parent_key = str(item.get("parent_key") or "").strip()
    if parent_key:
        item["parent_key"] = _normalise_legacy_auto_key(parent_key)

    if original_key and original_key != key:
        aliases = [
            str(value)
            for value in (item.get("key_aliases") or [])
            if str(value or "").strip()
        ]
        aliases.append(original_key)
        item["key_aliases"] = sorted({value for value in aliases if value != key})
    return item


def load_auto_permission_items():
    """Load runtime-discovered button permissions from the registry file."""
    path = get_auto_permissions_registry_path()
    cache_token = _auto_permissions_cache_token(path)
    if cache_token in _AUTO_PERMISSION_ITEMS_CACHE:
        return [dict(item) for item in _AUTO_PERMISSION_ITEMS_CACHE[cache_token]]

    if not path.exists():
        _AUTO_PERMISSION_ITEMS_CACHE[cache_token] = ()
        return []

    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        _AUTO_PERMISSION_ITEMS_CACHE[cache_token] = ()
        return []

    permissions = data.get("permissions", {})
    if isinstance(permissions, dict):
        items = permissions.values()
    elif isinstance(permissions, list):
        items = permissions
    else:
        return []

    clean_items_by_key = {}
    static_keys = set(get_static_permission_keys())
    for item in items:
        if not isinstance(item, dict):
            continue
        item = _normalise_auto_item(item)
        if (
            item.get("key")
            and item.get("parent_key")
            and item.get("permission_target", True)
            and str(item.get("key")) not in static_keys
        ):
            clean_items_by_key[str(item.get("key"))] = item

    clean_items = tuple(sorted(
        _with_synthesized_table_containers(clean_items_by_key.values()),
        key=lambda item: (
            str(item.get("parent_key") or ""),
            str(item.get("context_label") or ""),
            str(item.get("label") or ""),
            str(item.get("key") or ""),
        ),
    ))
    _AUTO_PERMISSION_ITEMS_CACHE.clear()
    _AUTO_PERMISSION_ITEMS_CACHE[cache_token] = clean_items
    return [dict(item) for item in clean_items]


def _permission_snapshot_cache_key(include_auto=True):
    if not include_auto:
        return ("static",)
    return ("auto", _auto_permissions_cache_token())


def _build_permission_tree(include_auto=True):
    """Return a copy of the permission tree, optionally merged with auto buttons."""
    tree = copy.deepcopy(PERMISSION_TREE)
    if include_auto:
        merge_auto_permissions(tree, load_auto_permission_items())
    return tree


def _permission_snapshot(include_auto=True):
    cache_key = _permission_snapshot_cache_key(include_auto)
    snapshot = _PERMISSION_SNAPSHOT_CACHE.get(cache_key)
    if snapshot is None:
        tree = _build_permission_tree(include_auto)
        keys = tuple(flatten_permission_keys(tree))
        parent_map = build_permission_parent_map(tree)
        snapshot = (tree, keys, parent_map)
        _PERMISSION_SNAPSHOT_CACHE.clear()
        _PERMISSION_SNAPSHOT_CACHE[cache_key] = snapshot
    return snapshot


def get_permission_tree(include_auto=True):
    """Return a copy of the permission tree, optionally merged with auto buttons."""
    tree, _keys, _parent_map = _permission_snapshot(include_auto)
    return copy.deepcopy(tree)


def merge_auto_permissions(tree, auto_items):
    """Attach discovered runtime UI permissions below their owning UI node."""
    if not auto_items:
        return tree

    static_keys = set(get_static_permission_keys())
    auto_items = [
        item
        for item in auto_items
        if item.get("key") and str(item.get("key")) not in static_keys
    ]
    if not auto_items:
        return tree

    auto_items = _with_synthesized_table_containers(auto_items)

    fallback_root = None
    nodes_by_key = {
        node.get("key"): node
        for node in iter_permission_nodes(tree)
        if node.get("key")
    }
    records_by_key = {
        item["key"]: item
        for item in auto_items
        if item.get("key")
    }

    def ensure_fallback_root():
        nonlocal fallback_root
        if fallback_root is None:
            fallback_root = {
                "id": "auto_permissions",
                "label": "Interfaces detectees automatiquement",
                "icon": "fa5s.window-maximize",
                "children": [],
            }
            tree.append(fallback_root)
        return fallback_root

    def ensure_parent_node(parent_key, items=None):
        parent_node = nodes_by_key.get(parent_key)
        if parent_node is not None:
            return parent_node

        parent_record = records_by_key.get(parent_key)
        if parent_record is not None:
            return insert_record_node(parent_record)

        root = ensure_fallback_root()
        parent_node = _find_auto_scope_node(root.setdefault("children", []), parent_key)
        if parent_node is None:
            parent_node = {
                "key": parent_key,
                "label": _auto_scope_label(parent_key, items or []),
                "icon": "fa5s.window-maximize",
                "auto": True,
                "children": [],
            }
            root["children"].append(parent_node)
            nodes_by_key[parent_key] = parent_node
        return parent_node

    def insert_record_node(item):
        existing = nodes_by_key.get(item["key"])
        if existing is not None:
            return existing

        parent_node = ensure_parent_node(item["parent_key"], [item])
        node = _auto_node_from_record(item)
        parent_node.setdefault("children", []).append(node)
        nodes_by_key[item["key"]] = node
        return node

    for item in auto_items:
        if item.get("record_type") == "container":
            insert_record_node(item)

    for item in auto_items:
        if item.get("record_type") == "container":
            continue
        parent_node = ensure_parent_node(item["parent_key"], [item])
        _append_auto_leaf(parent_node, item)
    return tree


def find_permission_node(nodes, key):
    """Find a node by key in a permission tree."""
    for node in nodes:
        if node.get("key") == key:
            return node
        child = find_permission_node(node.get("children") or [], key)
        if child is not None:
            return child
    return None


def _find_child_group(children, group_id):
    for child in children:
        if child.get("id") == group_id:
            return child
    return None


def _find_child_key(children, key):
    for child in children:
        if child.get("key") == key:
            return child
    return None


def _append_auto_leaf(parent_node, item):
    parent_children = parent_node.setdefault("children", [])
    if _find_child_key(parent_children, item["key"]) is not None:
        return

    if item.get("record_type") == "table_column":
        group_node = _ensure_auto_group(parent_node, item, "columns", "Colonnes")
        group_children = group_node.setdefault("children", [])
        if _find_child_key(group_children, item["key"]) is None:
            group_children.append(_auto_leaf_from_record(item))
        return

    if item.get("record_type") == "display_field":
        group_node = _ensure_auto_group(parent_node, item, "display_fields", "Informations affichees")
        group_children = group_node.setdefault("children", [])
        if _find_child_key(group_children, item["key"]) is None:
            group_children.append(_auto_leaf_from_record(item))
        return

    context_slug = item.get("context_slug") or "actions"
    context_label = item.get("context_label") or "Boutons et actions"
    group_node = _ensure_auto_group(parent_node, item, context_slug, context_label)
    group_children = group_node.setdefault("children", [])
    if _find_child_key(group_children, item["key"]) is None:
        group_children.append(_auto_leaf_from_record(item))


def _ensure_auto_group(parent_node, item, context_slug, context_label):
    parent_children = parent_node.setdefault("children", [])
    context_slug = context_slug or "actions"
    context_label = context_label or "Boutons et actions"
    group_id = f"auto_group_{item['parent_key']}_{context_slug}"
    group_node = _find_child_group(parent_children, group_id)
    if group_node is None:
        icon_item = dict(item)
        icon_item["context_slug"] = context_slug
        group_node = {
            "id": group_id,
            "label": context_label,
            "icon": _auto_group_icon(icon_item),
            "auto": True,
            "children": [],
        }
        parent_children.append(group_node)
    return group_node


def _with_synthesized_table_containers(auto_items):
    """Ensure table columns always have a visible table node in the tree."""
    items = [dict(item) for item in auto_items]
    keys = {str(item.get("key") or "") for item in items if item.get("key")}
    synthesized = []

    for item in items:
        if item.get("record_type") != "table_column":
            continue

        table_key = str(item.get("parent_key") or "").strip()
        if not table_key or table_key in keys:
            continue

        table_parent_key = (
            str(item.get("container_parent_key") or "").strip()
            or _infer_auto_container_parent_key(table_key)
        )
        table_label = str(item.get("parent_label") or "").strip() or "Tableau de donnees"
        synthesized.append(
            {
                "key": table_key,
                "label": table_label,
                "parent_key": table_parent_key,
                "parent_label": "",
                "context_label": "Tableau de donnees",
                "context_slug": "tableau_de_donnees",
                "record_type": "container",
                "control_type": "data_container",
                "container_class": str(item.get("container_class") or "QTableWidget"),
                "permission_target": True,
                "customizable": True,
                "auto": True,
                "source": item.get("source") or "",
            }
        )
        keys.add(table_key)

    return items + synthesized


def _infer_auto_container_parent_key(container_key):
    key = str(container_key or "").strip()
    marker = ".container."
    if marker not in key:
        return ""

    if key.startswith("auto."):
        return key[len("auto."):].split(marker, 1)[0]

    return key.split(marker, 1)[0]


def _auto_node_from_record(item):
    return {
        "key": item["key"],
        "label": item.get("label") or item["key"],
        "icon": _auto_record_icon(item),
        "auto": True,
        "record_type": item.get("record_type"),
        "children": [],
    }


def _auto_leaf_from_record(item):
    return {
        "key": item["key"],
        "label": item.get("label") or item["key"],
        "icon": _auto_record_icon(item),
        "auto": True,
        "record_type": item.get("record_type"),
    }


def _auto_record_icon(item):
    record_type = item.get("record_type") or item.get("control_type")
    if record_type == "container":
        if item.get("control_type") == "data_container" and "table" in str(item.get("container_class", "")).lower():
            return "fa5s.table"
        return "fa5s.layer-group"
    if record_type == "table_column":
        return "fa5s.columns"
    if record_type == "display_field":
        return "fa5s.info-circle"
    if record_type == "action":
        return "fa5s.bolt"
    return "fa5s.mouse-pointer"


def _auto_group_icon(item):
    if item.get("context_slug") == "columns":
        return "fa5s.columns"
    if item.get("context_slug") == "display_fields":
        return "fa5s.info-circle"
    return "fa5s.mouse-pointer"


def _find_auto_scope_node(children, key):
    for child in children:
        if child.get("key") == key:
            return child
    return None


def _auto_scope_label(parent_key, items):
    for item in items:
        label = item.get("parent_label")
        if label:
            return label
    return parent_key


def iter_permission_nodes(nodes=None):
    """Yield every node in depth-first order."""
    for node in nodes or get_permission_tree():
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


def get_static_permission_keys():
    """Return predefined catalog keys only, without runtime-discovered items."""
    global _STATIC_PERMISSION_KEYS_CACHE
    if _STATIC_PERMISSION_KEYS_CACHE is None:
        _STATIC_PERMISSION_KEYS_CACHE = tuple(flatten_permission_keys(PERMISSION_TREE))
    return list(_STATIC_PERMISSION_KEYS_CACHE)


def is_static_permission_key(key):
    """Return True when a key belongs to the predefined permission catalog."""
    global _STATIC_PERMISSION_KEY_SET_CACHE
    if _STATIC_PERMISSION_KEY_SET_CACHE is None:
        _STATIC_PERMISSION_KEY_SET_CACHE = set(get_static_permission_keys())
    return str(key or "") in _STATIC_PERMISSION_KEY_SET_CACHE


def build_permission_parent_map(nodes=None, parent_keys=None, parent_map=None):
    """Map every key to its keyed ancestors from root to parent."""
    if parent_keys is None:
        parent_keys = []
    if parent_map is None:
        parent_map = {}
    for node in nodes or get_permission_tree():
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
    _current_tree, all_keys, parent_map = _permission_snapshot()
    raw_keys = list(permission_keys or [])
    selected = set(raw_keys)
    for key in list(selected):
        selected.update(parent_map.get(key, []))

    ordered = [key for key in all_keys if key in selected]
    seen = set(ordered)
    for key in raw_keys:
        if key not in seen:
            ordered.append(key)
            seen.add(key)
    return ordered


ALL_PERMISSION_KEYS = flatten_permission_keys(get_permission_tree())
PERMISSION_PARENT_KEYS = build_permission_parent_map(get_permission_tree())
