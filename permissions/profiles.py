"""Named permission profiles for quick user provisioning."""

from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

from permissions.catalog import expand_permission_keys, flatten_permission_keys, get_permission_tree


PERMISSION_PROFILES_ENV = "GOLDSHOP_PERMISSION_PROFILES_PATH"
PERMISSION_PROFILES_PATH = Path("config") / "permission_profiles.json"


DEFAULT_PERMISSION_PROFILES = [
    {
        "id": "sales_counter",
        "name": "Vendeur caisse",
        "description": "Acces POS, session de caisse, ventes et versements courants.",
        "permissions": [
            "nav_sales",
            "nav_pos",
            "sales_view",
            "act_session_open",
            "act_session_close",
            "nav_versement",
            "versement_view",
            "act_versement_add",
            "act_versement_print",
            "act_versement_create_facture",
            "nav_client_commands",
            "client_command_view",
            "client_command_create",
            "client_command_payment",
        ],
        "system": True,
    },
    {
        "id": "sales_supervisor",
        "name": "Responsable vente",
        "description": "Vente complete avec remises, annulations, rapports et historique.",
        "permissions": [
            "nav_sales",
            "nav_pos",
            "sales_view",
            "act_session_open",
            "act_session_close",
            "act_pos_discount",
            "act_pos_cancel",
            "nav_versement",
            "versement_view",
            "act_versement_add",
            "act_versement_print",
            "act_versement_create_facture",
            "act_versement_reverse_payment",
            "act_versement_regularise_facture",
            "act_versement_withdraw_free",
            "act_sale_correction",
            "nav_client_commands",
            "client_command_view",
            "client_command_create",
            "client_command_payment",
            "client_command_update",
            "client_command_inventory",
            "client_command_cancel",
            "nav_history",
            "tab_hist_sales",
            "tab_hist_sessions",
            "nav_reports",
            "nav_reports_view",
        ],
        "system": True,
    },
    {
        "id": "inventory_operator",
        "name": "Operateur stock",
        "description": "Consultation stock, ajout de produits et impression etiquettes.",
        "permissions": [
            "nav_inventory",
            "tab_inv_list",
            "inventory_view",
            "tab_inv_form",
            "act_inv_add",
            "act_inv_print",
        ],
        "system": True,
    },
    {
        "id": "inventory_manager",
        "name": "Responsable stock",
        "description": "Gestion complete du stock, couts, modification et suppression.",
        "permissions": [
            "nav_inventory",
            "tab_inv_list",
            "tab_inv_form",
            "inventory_view",
            "act_inv_add",
            "act_inv_edit",
            "act_inv_delete",
            "act_inv_print",
            "act_inv_cost",
            "nav_inventory_count",
            "inventory_count_view",
            "inventory_count_create",
            "inventory_count_count",
            "inventory_count_status",
            "nav_data",
            "nav_data_view",
            "act_master_manage",
            "act_master_edit",
        ],
        "system": True,
    },
    {
        "id": "backoffice_manager",
        "name": "Gestion back-office",
        "description": "Partenaires, finance, atelier, rapports et donnees de base.",
        "permissions": [
            "nav_partners",
            "tab_clients",
            "tab_suppliers",
            "act_client_manage",
            "client_credit_create",
            "client_credit_update",
            "nav_client_commands",
            "client_command_view",
            "client_command_create",
            "client_command_payment",
            "client_command_update",
            "client_command_inventory",
            "client_command_cancel",
            "act_sup_manage",
            "supplier_credit_create",
            "supplier_credit_update",
            "nav_official_suppliers",
            "official_supplier_view",
            "official_supplier_create",
            "official_supplier_update",
            "official_supplier_operation_create",
            "official_supplier_operation_update",
            "official_supplier_operation_delete",
            "official_supplier_summary",
            "official_supplier_import",
            "nav_services",
            "tab_repairs",
            "tab_artisans",
            "act_repair_manage",
            "act_artisan_manage",
            "nav_finance",
            "finance_view",
            "tab_treasury_ops",
            "tab_cashbox",
            "tab_metal_pieces",
            "tab_expenses",
            "act_cash_manage",
            "act_metal_piece_manage",
            "act_expense_manage",
            "nav_reports",
            "nav_reports_view",
            "act_report_export",
        ],
        "system": True,
    },
    {
        "id": "admin_full",
        "name": "Administrateur complet",
        "description": "Toutes les permissions connues, y compris les elements detectes automatiquement.",
        "all_permissions": True,
        "permissions": [],
        "system": True,
    },
]


def get_permission_profiles_path():
    return Path(os.environ.get(PERMISSION_PROFILES_ENV, PERMISSION_PROFILES_PATH))


def load_permission_profiles():
    """Return system profiles plus user-defined profiles."""
    profiles = [copy.deepcopy(profile) for profile in DEFAULT_PERMISSION_PROFILES]
    custom = _load_custom_profiles()
    profiles.extend(custom)
    return profiles


def get_permission_profile(profile_id):
    for profile in load_permission_profiles():
        if profile.get("id") == profile_id:
            return profile
    return None


def resolve_profile_permissions(profile):
    """Resolve a profile to concrete permission keys for the current catalog."""
    if not profile:
        return []
    if profile.get("all_permissions"):
        return flatten_permission_keys(get_permission_tree())
    return expand_permission_keys(_normalise_permissions(profile.get("permissions")))


def save_permission_profile(name, permissions, description="", profile_id=None):
    """Create or update a user-defined profile."""
    name = str(name or "").strip()
    if not name:
        raise ValueError("Le nom du profil est obligatoire.")

    profile_id = str(profile_id or _slugify(name)).strip()
    if _is_system_profile(profile_id):
        raise ValueError("Impossible de modifier un profil systeme.")

    custom_profiles = _load_custom_profiles()
    cleaned_permissions = expand_permission_keys(_normalise_permissions(permissions))
    profile = {
        "id": profile_id,
        "name": name,
        "description": str(description or "").strip(),
        "permissions": cleaned_permissions,
        "system": False,
    }

    replaced = False
    for index, existing in enumerate(custom_profiles):
        if existing.get("id") == profile_id:
            custom_profiles[index] = profile
            replaced = True
            break
    if not replaced:
        custom_profiles.append(profile)

    _write_custom_profiles(custom_profiles)
    return profile


def delete_permission_profile(profile_id):
    if _is_system_profile(profile_id):
        raise ValueError("Impossible de supprimer un profil systeme.")

    custom_profiles = [
        profile
        for profile in _load_custom_profiles()
        if profile.get("id") != profile_id
    ]
    _write_custom_profiles(custom_profiles)


def _load_custom_profiles():
    path = get_permission_profiles_path()
    if not path.exists():
        return []

    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return []

    items = data.get("profiles", []) if isinstance(data, dict) else []
    profiles = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        profile_id = str(item.get("id") or _slugify(name)).strip()
        if not name or not profile_id:
            continue
        profiles.append(
            {
                "id": profile_id,
                "name": name,
                "description": str(item.get("description") or "").strip(),
                "permissions": _normalise_permissions(item.get("permissions")),
                "system": False,
            }
        )
    return sorted(profiles, key=lambda profile: profile["name"].lower())


def _write_custom_profiles(profiles):
    path = get_permission_profiles_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "profiles": sorted(profiles, key=lambda profile: profile["name"].lower()),
    }
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False, sort_keys=True)
    temp_path.replace(path)


def _normalise_permissions(permissions):
    if isinstance(permissions, str):
        try:
            permissions = json.loads(permissions)
        except Exception:
            permissions = []
    if not isinstance(permissions, (list, tuple, set)):
        return []

    seen = set()
    result = []
    for key in permissions:
        key = str(key or "").strip()
        if key and key not in seen:
            result.append(key)
            seen.add(key)
    return result


def _is_system_profile(profile_id):
    return any(profile["id"] == profile_id for profile in DEFAULT_PERMISSION_PROFILES)


def _slugify(value):
    text = re.sub(r"[^a-zA-Z0-9]+", "_", str(value or "")).strip("_").lower()
    return text or "profile"
