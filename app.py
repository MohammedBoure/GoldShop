import json
import hmac
import logging
import os
import secrets
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from urllib.parse import urlencode

from flask import Flask, Response, g, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException

from database.base import Database
from database.client_manager import ClientManager
from database.client_payment_manager import ClientPaymentManager
from database.inventory_manager import InventoryManager
from database.repair_manager import RepairManager
from database.reports_manager import ReportsManager
from database.sales_manager.sale_reader import SaleReader
from database.statistics_manager import StatisticsManager
from database.supplier_manager import SupplierManager
from database.treasury_manager import TreasuryManager
from web_security import (
    clear_failed_logins,
    get_or_create_web_session_secret,
    login_is_rate_limited,
    record_failed_login,
    verify_web_password,
    web_auth_revision,
    web_password_configured,
)


logger = logging.getLogger("JEWELLERY_SYS")

flask_app = Flask(__name__)
flask_app.url_map.strict_slashes = False
flask_app.config.update(
    SECRET_KEY=get_or_create_web_session_secret(),
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("WEB_HTTPS_ONLY", "").strip().lower() in {"1", "true", "yes", "on"},
)

db = Database()
sale_reader = SaleReader(db)
payment_manager = ClientPaymentManager(db)
inventory_manager = InventoryManager(db)
client_manager = ClientManager(db)
supplier_manager = SupplierManager(db)
stats_manager = StatisticsManager(db)
repair_manager = RepairManager(db)
treasury_manager = TreasuryManager(db)
reports_manager = ReportsManager(db)

READ_ONLY_METHODS = {"GET", "HEAD", "OPTIONS"}
WRITE_POST_PATHS = {"/api/v1/market-price/gold"}
PUBLIC_WEB_PATHS = {"/login"}
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
DEFAULT_LANGUAGE = "ar"
LANGUAGE_COOKIE = "goldshop_lang"
TRANSLATIONS_DIR = os.path.join(os.path.dirname(__file__), "translations")
SUPPORTED_LANGUAGES = {
    "ar": {"name": "العربية", "dir": "rtl"},
    "fr": {"name": "Français", "dir": "ltr"},
}

REFERENCE_TABLES = {
    "categories": {
        "table": "Categories",
        "columns": "id, name, invoice_display_name",
        "order": "name ASC",
    },
    "metal-types": {
        "table": "MetalTypes",
        "columns": "id, name, purity_value, metal_category, description, invoice_display_name",
        "order": "purity_value DESC, name ASC",
    },
    "product-names": {
        "table": "ProductNames",
        "columns": "id, name",
        "order": "name ASC",
    },
    "storage-locations": {
        "table": "StorageLocations",
        "columns": "id, name",
        "order": "name ASC",
    },
    "currencies": {
        "table": "Currencies",
        "columns": "id, code, name, symbol, exchange_rate, is_base",
        "order": "is_base DESC, id ASC",
    },
    "treasury-locations": {
        "table": "TreasuryLocations",
        "columns": "id, name, type, description, is_active, created_at",
        "order": "type ASC, name ASC",
    },
    "expense-categories": {
        "table": "ExpenseCategories",
        "columns": "id, name",
        "order": "name ASC",
    },
    "invoice-notes": {
        "table": "InvoiceNotes",
        "columns": "id, note_text",
        "order": "note_text ASC",
    },
    "black-market-rates": {
        "table": "BlackMarketRates",
        "columns": "id, currency_name, buy_price, sell_price, retrieved_at, source",
        "order": "retrieved_at DESC, id DESC",
        "limit": 50,
    },
}


def _normalize_language(value):
    lang = str(value or "").strip().lower().replace("_", "-").split("-", 1)[0]
    return lang if lang in SUPPORTED_LANGUAGES else None


def _deep_merge(base, override):
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


@lru_cache(maxsize=None)
def _load_language(lang):
    path = os.path.join(TRANSLATIONS_DIR, f"{lang}.json")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        logger.warning("Missing translation file: %s", path)
    except json.JSONDecodeError as error:
        logger.warning("Invalid translation file %s: %s", path, error)
    return {}


@lru_cache(maxsize=None)
def _translation_bundle(lang):
    selected = _normalize_language(lang) or DEFAULT_LANGUAGE
    base = _load_language(DEFAULT_LANGUAGE)
    if selected == DEFAULT_LANGUAGE:
        return base
    return _deep_merge(base, _load_language(selected))


def _resolve_language():
    explicit = _normalize_language(request.args.get("lang"))
    if explicit:
        return explicit

    cookie_lang = _normalize_language(request.cookies.get(LANGUAGE_COOKIE))
    if cookie_lang:
        return cookie_lang

    accepted = request.accept_languages.best_match(list(SUPPORTED_LANGUAGES.keys()))
    return _normalize_language(accepted) or DEFAULT_LANGUAGE


def _current_language():
    return getattr(g, "lang", DEFAULT_LANGUAGE)


def _current_direction():
    return SUPPORTED_LANGUAGES[_current_language()]["dir"]


def _translate_key(key, lang=None, default=None, **kwargs):
    value = _translation_bundle(lang or _current_language())
    for part in str(key).split("."):
        if not isinstance(value, dict) or part not in value:
            value = default if default is not None else key
            break
        value = value[part]

    if not isinstance(value, str):
        value = default if default is not None else str(value)

    if kwargs:
        try:
            return value.format(**kwargs)
        except (KeyError, ValueError):
            return value
    return value


def _url_with_lang(lang):
    target_lang = _normalize_language(lang) or DEFAULT_LANGUAGE
    args = request.args.to_dict(flat=True)
    args["lang"] = target_lang
    return f"{request.path}?{urlencode(args)}"


def _safe_next_path(value):
    path = str(value or "").strip()
    if path.startswith("/") and not path.startswith("//") and not path.startswith("/login"):
        return path
    return "/sales"


def _csrf_token():
    token = session.get("web_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["web_csrf_token"] = token
    return token


def _valid_csrf_token(value):
    expected = str(session.get("web_csrf_token") or "")
    supplied = str(value or "")
    return bool(expected and supplied and hmac.compare_digest(expected, supplied))


def _is_web_authenticated():
    if not session.get("web_authenticated") or not web_password_configured():
        return False
    revision = str(session.get("web_auth_revision") or "")
    expected_revision = web_auth_revision()
    return bool(revision and expected_revision and hmac.compare_digest(revision, expected_revision))


def _to_jsonable(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, dict):
        return {str(k): _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_jsonable(item) for item in value]
    return value


def _json_response(payload, status=200):
    return Response(
        json.dumps(_to_jsonable(payload), ensure_ascii=False),
        status=status,
        mimetype="application/json; charset=utf-8",
    )


def _ok(data=None, status=200, **meta):
    payload = {"success": True, "data": data if data is not None else {}}
    if meta:
        payload["meta"] = meta
    return _json_response(payload, status=status)


def _json_error(message, status=400, **extra):
    payload = {"success": False, "error": message}
    if extra:
        payload.update(extra)
    return _json_response(payload, status=status)


def _int_arg(name, default=None, min_value=None, max_value=None):
    raw = request.args.get(name)
    if raw in (None, ""):
        value = default
    else:
        try:
            value = int(raw)
        except (TypeError, ValueError):
            value = default

    if value is None:
        return value
    if min_value is not None:
        value = max(min_value, value)
    if max_value is not None:
        value = min(max_value, value)
    return value


def _float_arg(name, default=None):
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def _str_arg(name, default=""):
    raw = request.args.get(name, default)
    if raw is None:
        return default
    return str(raw).strip()


def _bool_arg(name, default=False):
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def _page_args(default_per_page=DEFAULT_PAGE_SIZE):
    page = _int_arg("page", 1, min_value=1)
    per_page = _int_arg(
        "per_page",
        default_per_page,
        min_value=1,
        max_value=MAX_PAGE_SIZE,
    )
    return page, per_page, (page - 1) * per_page


def _date_range_args():
    start_date = _str_arg("start_date") or None
    end_date = _str_arg("end_date") or None
    if start_date and not end_date:
        end_date = date.today().isoformat()
    elif end_date and not start_date:
        start_date = "1900-01-01"
    return start_date, end_date


def _fetch_rows(query, params=()):
    with db.get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query, tuple(params))
        return cursor.fetchall()


def _fetch_one(query, params=()):
    with db.get_db_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query, tuple(params))
        return cursor.fetchone()


def _not_found(resource_name="Resource"):
    return _json_error(
        _translate_key("api.errors.not_found", resource=resource_name),
        status=404,
    )


def _reference_key(name):
    return str(name or "").strip().lower().replace("_", "-")


def _reference_rows(name, limit=None):
    key = _reference_key(name)
    config = REFERENCE_TABLES.get(key)
    if not config:
        return None

    requested_limit = limit if limit is not None else config.get("limit")
    query = (
        f"SELECT {config['columns']} "
        f"FROM {config['table']} "
        f"ORDER BY {config['order']}"
    )
    params = []
    if requested_limit:
        query += " LIMIT %s"
        params.append(int(requested_limit))
    return _fetch_rows(query, params)


def _catalog_payload():
    description_keys = [
        ("/api/health", "health"),
        ("/api/v1/dashboard", "dashboard"),
        ("/api/v1/sales", "sales"),
        ("/api/v1/sales/<id>", "sale_details"),
        ("/api/v1/inventory", "inventory"),
        ("/api/v1/inventory/<id>", "inventory_details"),
        ("/api/v1/market-price/gold", "gold_price_update"),
        ("/inventory", "inventory_page"),
        ("/finance", "finance_page"),
        ("/api/v1/clients", "clients"),
        ("/api/v1/clients/<id>", "client_details"),
        ("/api/v1/clients/<id>/balances", "client_balances"),
        ("/api/v1/clients/<id>/payments", "client_payments"),
        ("/api/v1/suppliers", "suppliers"),
        ("/api/v1/suppliers/<id>/balances", "supplier_balances"),
        ("/api/v1/suppliers/<id>/history", "supplier_history"),
        ("/api/v1/payments", "payments"),
        ("/api/v1/expenses", "expenses"),
        ("/api/v1/repairs", "repairs"),
        ("/api/v1/treasury/balances", "treasury_balances"),
        ("/api/v1/references", "references"),
        ("/api/v1/search", "search"),
    ]
    return {
        "mode": "authenticated-web",
        "mode_label": _translate_key("api.mode.authenticated"),
        "write_methods_blocked": ["PUT", "PATCH", "DELETE"],
        "other_post_requests_blocked": True,
        "write_endpoints": sorted(WRITE_POST_PATHS),
        "version": "v1",
        "endpoints": [
            {
                "path": path,
                "description": _translate_key(f"api.descriptions.{key}"),
            }
            for path, key in description_keys
        ],
        "reference_sets": sorted(REFERENCE_TABLES.keys()),
    }


@flask_app.before_request
def set_request_language():
    g.lang = _resolve_language()
    return None


@flask_app.context_processor
def inject_i18n():
    lang = _current_language()
    return {
        "available_languages": SUPPORTED_LANGUAGES,
        "current_dir": _current_direction(),
        "current_lang": lang,
        "current_translations": _translation_bundle(lang),
        "csrf_token": _csrf_token,
        "web_authenticated": _is_web_authenticated(),
        "t": _translate_key,
        "url_with_lang": _url_with_lang,
    }


@flask_app.before_request
def require_web_authentication():
    path = request.path.rstrip("/") or "/"
    if path in PUBLIC_WEB_PATHS:
        return None
    if _is_web_authenticated():
        return None

    session.pop("web_authenticated", None)
    session.pop("web_auth_revision", None)
    if path.startswith("/api"):
        key = "auth.not_configured" if not web_password_configured() else "auth.required"
        return _json_error(_translate_key(key), status=401)
    return redirect(url_for("web_login", next=_safe_next_path(request.full_path.rstrip("?"))))


@flask_app.before_request
def enforce_read_only_api():
    if not request.path.startswith("/api"):
        return None
    if request.method == "OPTIONS":
        return _json_response({}, status=204)
    if request.method == "POST" and request.path.rstrip("/") in WRITE_POST_PATHS:
        if not _valid_csrf_token(request.headers.get("X-CSRF-Token")):
            return _json_error(_translate_key("auth.invalid_request"), status=403)
        return None
    if request.method not in READ_ONLY_METHODS:
        return _json_error(
            _translate_key("api.errors.read_only"),
            status=405,
        )
    return None


@flask_app.after_request
def add_api_headers(response):
    requested_lang = _normalize_language(request.args.get("lang"))
    if requested_lang:
        response.set_cookie(
            LANGUAGE_COOKIE,
            requested_lang,
            max_age=60 * 60 * 24 * 365,
            samesite="Lax",
        )

    if request.path.startswith("/api"):
        if request.path.rstrip("/") in WRITE_POST_PATHS:
            response.headers["X-API-Mode"] = "authenticated-write"
            response.headers["Allow"] = "POST, OPTIONS"
        else:
            response.headers["X-API-Mode"] = "authenticated-read"
            response.headers["Allow"] = "GET, HEAD, OPTIONS"

        allowed_origins = [
            origin.strip()
            for origin in os.getenv("READ_API_ALLOWED_ORIGINS", "").split(",")
            if origin.strip()
        ]
        request_origin = request.headers.get("Origin")
        if "*" in allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = "*"
        elif request_origin and request_origin in allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = request_origin
        if allowed_origins:
            response.headers["Access-Control-Allow-Methods"] = "GET, HEAD, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response


@flask_app.errorhandler(HTTPException)
def handle_http_exception(error):
    if request.path.startswith("/api"):
        return _json_error(error.description or error.name, status=error.code or 500)
    return error


@flask_app.errorhandler(Exception)
def handle_unexpected_exception(error):
    if request.path.startswith("/api"):
        logger.exception("Read API error: %s", error)
        return _json_error(_translate_key("api.errors.internal"), status=500)
    raise error


@flask_app.route("/login", methods=["GET", "POST"])
def web_login():
    next_path = _safe_next_path(request.values.get("next"))
    configured = web_password_configured()
    error = ""

    if request.method == "POST":
        client_key = request.remote_addr or "unknown"
        if not _valid_csrf_token(request.form.get("csrf_token")):
            error = _translate_key("auth.invalid_request")
        elif not configured:
            error = _translate_key("auth.not_configured")
        elif login_is_rate_limited(client_key):
            error = _translate_key("auth.rate_limited")
        elif not verify_web_password(request.form.get("password", "")):
            record_failed_login(client_key)
            error = _translate_key("auth.invalid_password")
        else:
            clear_failed_logins(client_key)
            session.clear()
            session.permanent = True
            session["web_authenticated"] = True
            session["web_auth_revision"] = web_auth_revision()
            _csrf_token()
            return redirect(next_path)

    return render_template(
        "login.html",
        login_error=error,
        next_path=next_path,
        web_password_is_configured=configured,
    )


@flask_app.route("/logout", methods=["POST"])
def web_logout():
    if not _valid_csrf_token(request.form.get("csrf_token")):
        return _json_error(_translate_key("auth.invalid_request"), status=403)
    session.clear()
    return redirect(url_for("web_login"))


@flask_app.route("/")
def index():
    return sales_page()


@flask_app.route("/sales")
def sales_page():
    return render_template("sales.html")


@flask_app.route("/versements")
def versements():
    return render_template("versements.html")


@flask_app.route("/inventory")
def inventory_page():
    return render_template("inventory.html")


@flask_app.route("/finance")
def finance_page():
    return render_template("finance.html")


@flask_app.route("/api")
@flask_app.route("/api/v1")
def api_catalog():
    return _ok(_catalog_payload())


@flask_app.route("/api/health")
@flask_app.route("/api/v1/health")
def api_health():
    _fetch_one("SELECT 1 AS ok")
    return _ok(
        {
            "status": "ok",
            "api_mode": "authenticated-web",
            "database": "connected",
        }
    )


@flask_app.route("/api/sales")
def api_sales():
    page = _int_arg("page", 1, min_value=1)
    per_page = _int_arg("per_page", 30, min_value=1, max_value=MAX_PAGE_SIZE)
    offset = (page - 1) * per_page
    start_date, end_date = _date_range_args()

    sales_data = sale_reader.get_excel_style_transactions_paginated(
        search_text=_str_arg("search"),
        debt_status=_str_arg("debt_status", "ALL") or "ALL",
        payment_type=_str_arg("payment_type", "ALL") or "ALL",
        start_date=start_date,
        end_date=end_date,
        limit=per_page,
        offset=offset,
    )
    return _json_response(sales_data)


@flask_app.route("/api/v1/dashboard")
def api_dashboard():
    days = _int_arg("days", 30, min_value=1, max_value=365)
    return _ok(
        {
            "metrics": stats_manager.get_dashboard_metrics(),
            "sales_trend": stats_manager.get_sales_trend(days=days),
            "purchases_trend": stats_manager.get_purchases_trend(days=days),
            "alerts": stats_manager.get_active_alerts(),
        },
        days=days,
    )


@flask_app.route("/api/v1/sales")
def api_v1_sales():
    page, per_page, offset = _page_args(default_per_page=30)
    start_date, end_date = _date_range_args()
    data = sale_reader.get_excel_style_transactions_paginated(
        search_text=_str_arg("search"),
        debt_status=_str_arg("debt_status", "ALL") or "ALL",
        payment_type=_str_arg("payment_type", "ALL") or "ALL",
        start_date=start_date,
        end_date=end_date,
        limit=per_page,
        offset=offset,
    )
    return _ok(
        data,
        page=page,
        per_page=per_page,
        returned=len(data),
        has_more=len(data) == per_page,
    )


@flask_app.route("/api/v1/sales/<int:sale_id>")
def api_v1_sale_details(sale_id):
    sale = sale_reader.get_sale_details(sale_id)
    if not sale:
        return _not_found("Sale")
    return _ok(sale)


@flask_app.route("/api/v1/inventory")
def api_v1_inventory():
    page, per_page, offset = _page_args()
    items, total_count, total_weight = inventory_manager.get_inventory_paginated(
        limit=per_page,
        offset=offset,
        search_text=_str_arg("search") or None,
        show_zero_stock=_bool_arg("show_zero_stock", False),
        category_id=_int_arg("category_id"),
        metal_type_id=_int_arg("metal_type_id"),
        location_id=_int_arg("location_id"),
        sort_col=_int_arg("sort_col", 0, min_value=0),
        sort_dir=_str_arg("sort_dir", "DESC") or "DESC",
        status_filter=_str_arg("status", "ALL") or "ALL",
        min_weight=_float_arg("min_weight"),
        max_weight=_float_arg("max_weight"),
    )
    return _ok(
        items,
        page=page,
        per_page=per_page,
        total=total_count,
        total_weight=total_weight,
        has_more=(page * per_page) < int(total_count or 0),
    )


@flask_app.route("/api/v1/inventory/<int:item_id>")
def api_v1_inventory_item(item_id):
    item = inventory_manager.get_item_by_id(item_id)
    if not item:
        return _not_found("Inventory item")
    return _ok(item)


@flask_app.route("/api/v1/inventory/barcode/<path:barcode>")
def api_v1_inventory_barcode(barcode):
    item = inventory_manager.get_item_by_barcode(barcode)
    if not item:
        return _not_found("Inventory item")
    return _ok(item)


@flask_app.route("/api/v1/market-price/gold", methods=["POST"])
def api_v1_gold_price_update():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(_translate_key("api.errors.invalid_payload"), status=400)

    try:
        reference_metal_id = int(payload.get("reference_metal_id"))
        new_price = float(payload.get("new_price"))
        raw_target_ids = payload.get("target_metal_ids")
        if not isinstance(raw_target_ids, list):
            raise ValueError
        target_metal_ids = list(dict.fromkeys(int(value) for value in raw_target_ids))
    except (TypeError, ValueError):
        return _json_error(_translate_key("api.errors.invalid_price_update"), status=400)

    if new_price <= 0 or new_price > 1000000 or not target_metal_ids:
        return _json_error(_translate_key("api.errors.invalid_price_update"), status=400)

    reference_metal = _fetch_one(
        """
        SELECT id, name, purity_value, metal_category
        FROM MetalTypes
        WHERE id = %s AND metal_category = 'GOLD'
        """,
        (reference_metal_id,),
    )
    placeholders = ",".join(["%s"] * len(target_metal_ids))
    target_metals = _fetch_rows(
        f"""
        SELECT id, name, purity_value, metal_category
        FROM MetalTypes
        WHERE id IN ({placeholders}) AND metal_category = 'GOLD'
        ORDER BY purity_value DESC, name ASC
        """,
        target_metal_ids,
    )
    if not reference_metal or len(target_metals) != len(target_metal_ids):
        return _json_error(_translate_key("api.errors.gold_metals_only"), status=400)

    raw_update_currency = payload.get("update_currency", True)
    update_currency = (
        str(raw_update_currency).strip().lower() in {"1", "true", "yes", "on"}
        if isinstance(raw_update_currency, str)
        else bool(raw_update_currency)
    )
    affected = inventory_manager.update_market_price_by_reference(
        reference_purity=float(reference_metal["purity_value"]),
        new_price=new_price,
        target_metal_ids=target_metal_ids,
        currency_code="OR" if update_currency else None,
    )
    if affected < 0:
        return _json_error(_translate_key("api.errors.price_update_failed"), status=500)

    logger.info(
        "Web gold price update completed: reference_metal_id=%s new_price=%s affected=%s",
        reference_metal_id,
        new_price,
        affected,
    )
    return _ok(
        {
            "affected": affected,
            "new_price": new_price,
            "reference_metal": reference_metal,
            "target_metals": target_metals,
            "currency_updated": update_currency,
        }
    )


@flask_app.route("/api/v1/clients")
def api_v1_clients():
    page, per_page, offset = _page_args()
    search = _str_arg("search")
    data = client_manager.get_clients_paginated(
        search_text=search,
        limit=per_page,
        offset=offset,
    )

    params = []
    where = ""
    if search:
        where = "WHERE c.name LIKE %s OR c.phone LIKE %s"
        params.extend([f"%{search}%", f"%{search}%"])
    total_row = _fetch_one(f"SELECT COUNT(*) AS total FROM Clients c {where}", params)
    total = int(total_row["total"] or 0) if total_row else 0

    return _ok(
        data,
        page=page,
        per_page=per_page,
        total=total,
        has_more=(page * per_page) < total,
    )


@flask_app.route("/api/v1/clients/<int:client_id>")
def api_v1_client(client_id):
    client = client_manager.get_client_by_id(client_id)
    if not client:
        return _not_found("Client")
    return _ok(client)


@flask_app.route("/api/v1/clients/<int:client_id>/balances")
def api_v1_client_balances(client_id):
    if not client_manager.get_client_by_id(client_id):
        return _not_found("Client")
    return _ok(client_manager.get_client_current_balances(client_id))


@flask_app.route("/api/v1/clients/<int:client_id>/payments")
def api_v1_client_payments(client_id):
    if not client_manager.get_client_by_id(client_id):
        return _not_found("Client")
    return _ok(payment_manager.get_payments_by_client(client_id))


@flask_app.route("/api/v1/clients/<int:client_id>/unpaid-sales")
def api_v1_client_unpaid_sales(client_id):
    if not client_manager.get_client_by_id(client_id):
        return _not_found("Client")
    return _ok(sale_reader.get_unpaid_items_for_client(client_id))


@flask_app.route("/api/v1/clients/<int:client_id>/sales")
def api_v1_client_sales(client_id):
    page, per_page, offset = _page_args()
    if not client_manager.get_client_by_id(client_id):
        return _not_found("Client")
    rows = _fetch_rows(
        """
        SELECT s.*, c.name AS client_name
        FROM Sales s
        LEFT JOIN Clients c ON s.client_id = c.id
        WHERE s.client_id = %s
        ORDER BY s.sale_date DESC
        LIMIT %s OFFSET %s
        """,
        (client_id, per_page, offset),
    )
    total_row = _fetch_one(
        "SELECT COUNT(*) AS total FROM Sales WHERE client_id = %s",
        (client_id,),
    )
    total = int(total_row["total"] or 0) if total_row else 0
    return _ok(
        rows,
        page=page,
        per_page=per_page,
        total=total,
        has_more=(page * per_page) < total,
    )


@flask_app.route("/api/v1/suppliers")
def api_v1_suppliers():
    page, per_page, offset = _page_args()
    search = _str_arg("search").lower()
    suppliers = supplier_manager.get_all_suppliers()
    if search:
        suppliers = [
            item
            for item in suppliers
            if search in str(item.get("name", "")).lower()
            or search in str(item.get("phone", "")).lower()
        ]
    total = len(suppliers)
    data = suppliers[offset : offset + per_page]
    return _ok(
        data,
        page=page,
        per_page=per_page,
        total=total,
        has_more=(page * per_page) < total,
    )


@flask_app.route("/api/v1/suppliers/<int:supplier_id>")
def api_v1_supplier(supplier_id):
    supplier = _fetch_one(
        """
        SELECT s.*, mt.name AS base_metal_type_name
        FROM Suppliers s
        LEFT JOIN MetalTypes mt ON s.base_metal_type_id = mt.id
        WHERE s.id = %s
        """,
        (supplier_id,),
    )
    if not supplier:
        return _not_found("Supplier")
    return _ok(supplier)


@flask_app.route("/api/v1/suppliers/<int:supplier_id>/balances")
def api_v1_supplier_balances(supplier_id):
    if not _fetch_one("SELECT id FROM Suppliers WHERE id = %s", (supplier_id,)):
        return _not_found("Supplier")
    return _ok(supplier_manager.get_supplier_current_balances(supplier_id))


@flask_app.route("/api/v1/suppliers/<int:supplier_id>/history")
def api_v1_supplier_history(supplier_id):
    if not _fetch_one("SELECT id FROM Suppliers WHERE id = %s", (supplier_id,)):
        return _not_found("Supplier")
    start_date, end_date = _date_range_args()
    data = supplier_manager.get_supplier_history(
        supplier_id,
        start_date=start_date,
        end_date=end_date,
    )
    return _ok(data, total=len(data))


@flask_app.route("/api/v1/payments")
def api_v1_payments():
    page, per_page, offset = _page_args()
    base_query = """
        FROM ClientPayments cp
        JOIN Clients c ON cp.client_id = c.id
        LEFT JOIN Inventory i ON cp.inventory_id = i.id
        LEFT JOIN VersementOperations vo ON cp.versement_operation_id = vo.id
        WHERE 1=1
    """
    params = []
    search = _str_arg("search")
    client_id = _int_arg("client_id")
    sale_id = _int_arg("sale_id")
    payment_type = _str_arg("payment_type")
    start_date = _str_arg("start_date")
    end_date = _str_arg("end_date")

    if search:
        base_query += " AND (c.name LIKE %s OR cp.notes LIKE %s OR i.name LIKE %s)"
        params.extend([f"%{search}%", f"%{search}%", f"%{search}%"])
    if client_id:
        base_query += " AND cp.client_id = %s"
        params.append(client_id)
    if sale_id:
        base_query += " AND cp.sale_id = %s"
        params.append(sale_id)
    if payment_type:
        base_query += " AND cp.payment_type = %s"
        params.append(payment_type)
    if start_date:
        base_query += " AND DATE(cp.payment_date) >= %s"
        params.append(start_date)
    if end_date:
        base_query += " AND DATE(cp.payment_date) <= %s"
        params.append(end_date)

    total_row = _fetch_one(f"SELECT COUNT(*) AS total {base_query}", params)
    total = int(total_row["total"] or 0) if total_row else 0

    data = _fetch_rows(
        f"""
        SELECT cp.*, c.name AS client_name, i.name AS product_name,
               COALESCE(
                   vo.operation_number,
                   CONCAT('VRS-', LPAD(cp.versement_operation_id, 6, '0'))
               ) AS operation_number
        {base_query}
        ORDER BY cp.payment_date DESC
        LIMIT %s OFFSET %s
        """,
        [*params, per_page, offset],
    )
    return _ok(
        data,
        page=page,
        per_page=per_page,
        total=total,
        has_more=(page * per_page) < total,
    )


@flask_app.route("/api/v1/expenses")
def api_v1_expenses():
    page, per_page, offset = _page_args()
    base_query = """
        FROM Expenses e
        LEFT JOIN ExpenseCategories ec ON e.expense_category_id = ec.id
        LEFT JOIN TreasuryLocations l ON e.location_id = l.id
        LEFT JOIN Currencies c ON e.currency_id = c.id
        WHERE 1=1
    """
    params = []
    start_date = _str_arg("start_date")
    end_date = _str_arg("end_date")
    expense_type = _str_arg("expense_type")
    category_id = _int_arg("category_id")
    location_id = _int_arg("location_id")
    currency_id = _int_arg("currency_id")
    search = _str_arg("search")

    if start_date:
        base_query += " AND DATE(e.expense_date) >= %s"
        params.append(start_date)
    if end_date:
        base_query += " AND DATE(e.expense_date) <= %s"
        params.append(end_date)
    if expense_type and expense_type.lower() != "all":
        base_query += " AND e.expense_type = %s"
        params.append(expense_type)
    if category_id:
        base_query += " AND e.expense_category_id = %s"
        params.append(category_id)
    if location_id:
        base_query += " AND e.location_id = %s"
        params.append(location_id)
    if currency_id:
        base_query += " AND e.currency_id = %s"
        params.append(currency_id)
    if search:
        base_query += " AND (e.description LIKE %s OR e.beneficiary_name LIKE %s OR ec.name LIKE %s)"
        params.extend([f"%{search}%", f"%{search}%", f"%{search}%"])

    total_row = _fetch_one(f"SELECT COUNT(*) AS total {base_query}", params)
    total = int(total_row["total"] or 0) if total_row else 0
    data = _fetch_rows(
        f"""
        SELECT e.*, ec.name AS category_name, l.name AS location_name,
               c.code AS currency_code, c.symbol AS currency_symbol
        {base_query}
        ORDER BY e.expense_date DESC
        LIMIT %s OFFSET %s
        """,
        [*params, per_page, offset],
    )
    return _ok(
        data,
        page=page,
        per_page=per_page,
        total=total,
        has_more=(page * per_page) < total,
    )


@flask_app.route("/api/v1/repairs")
def api_v1_repairs():
    page, per_page, offset = _page_args()
    status_filter = _str_arg("status") or None
    start_date, end_date = _date_range_args()
    total = repair_manager.get_repairs_count(
        status_filter=status_filter,
        start_date=start_date,
        end_date=end_date,
    )
    data = repair_manager.get_all_repairs(
        status_filter=status_filter,
        start_date=start_date,
        end_date=end_date,
        limit=per_page,
        offset=offset,
    )
    return _ok(
        data,
        page=page,
        per_page=per_page,
        total=total,
        has_more=(page * per_page) < int(total or 0),
    )


@flask_app.route("/api/v1/repairs/<int:repair_id>")
def api_v1_repair(repair_id):
    repair = repair_manager.get_repair_by_id(repair_id)
    if not repair:
        return _not_found("Repair")
    return _ok(repair)


@flask_app.route("/api/v1/repairs/stats")
def api_v1_repair_stats():
    start_date, end_date = _date_range_args()
    return _ok(
        repair_manager.get_repair_statistics(
            start_date=start_date,
            end_date=end_date,
        )
    )


@flask_app.route("/api/v1/treasury/locations")
def api_v1_treasury_locations():
    data = treasury_manager.get_all_locations(
        type_filter=_str_arg("type") or None,
        only_active=not _bool_arg("include_inactive", False),
    )
    return _ok(data, total=len(data))


@flask_app.route("/api/v1/treasury/balances")
def api_v1_treasury_balances():
    return _ok(treasury_manager.get_all_balances())


@flask_app.route("/api/v1/treasury/transactions")
def api_v1_treasury_transactions():
    page, per_page, offset = _page_args()
    base_query = """
        FROM MoneyTransactions mt
        LEFT JOIN TreasuryLocations l ON mt.location_id = l.id
        LEFT JOIN Currencies c ON mt.currency_id = c.id
        LEFT JOIN Clients cl ON mt.client_id = cl.id
        WHERE 1=1
    """
    params = []
    location_id = _int_arg("location_id")
    currency_id = _int_arg("currency_id")
    start_date = _str_arg("start_date")
    end_date = _str_arg("end_date")
    transaction_type = _str_arg("transaction_type")

    if location_id:
        base_query += " AND mt.location_id = %s"
        params.append(location_id)
    if currency_id:
        base_query += " AND mt.currency_id = %s"
        params.append(currency_id)
    if transaction_type:
        base_query += " AND mt.transaction_type = %s"
        params.append(transaction_type)
    if start_date:
        base_query += " AND DATE(mt.transaction_date) >= %s"
        params.append(start_date)
    if end_date:
        base_query += " AND DATE(mt.transaction_date) <= %s"
        params.append(end_date)

    total_row = _fetch_one(f"SELECT COUNT(*) AS total {base_query}", params)
    total = int(total_row["total"] or 0) if total_row else 0
    data = _fetch_rows(
        f"""
        SELECT mt.*, l.name AS location_name, c.code AS currency_code,
               c.symbol AS currency_symbol, cl.name AS client_name
        {base_query}
        ORDER BY mt.transaction_date DESC, mt.id DESC
        LIMIT %s OFFSET %s
        """,
        [*params, per_page, offset],
    )
    return _ok(
        data,
        page=page,
        per_page=per_page,
        total=total,
        has_more=(page * per_page) < total,
    )


@flask_app.route("/api/v1/references")
def api_v1_references():
    return _ok({name: _reference_rows(name) for name in sorted(REFERENCE_TABLES)})


@flask_app.route("/api/v1/references/<path:name>")
def api_v1_reference(name):
    limit = _int_arg("limit", None, min_value=1, max_value=1000)
    rows = _reference_rows(name, limit=limit)
    if rows is None:
        return _not_found("Reference set")
    return _ok(rows, name=_reference_key(name), total=len(rows))


@flask_app.route("/api/v1/reports/daily")
def api_v1_report_daily():
    day = _str_arg("date") or date.today().isoformat()
    return _ok(reports_manager.get_daily_summary(day), date=day)


@flask_app.route("/api/v1/reports/range")
def api_v1_report_range():
    start_date = _str_arg("start_date") or date.today().isoformat()
    end_date = _str_arg("end_date") or start_date
    return _ok(
        reports_manager.get_custom_range_summary(start_date, end_date),
        start_date=start_date,
        end_date=end_date,
    )


@flask_app.route("/api/v1/reports/monthly")
def api_v1_report_monthly():
    today = date.today()
    year = _int_arg("year", today.year, min_value=2000, max_value=2100)
    month = _int_arg("month", today.month, min_value=1, max_value=12)
    return _ok(reports_manager.get_monthly_summary(year, month), year=year, month=month)


@flask_app.route("/api/v1/search")
def api_v1_search():
    query = _str_arg("q")
    if not query:
        return _ok({"clients": [], "inventory": [], "suppliers": [], "sales": []})

    limit = _int_arg("limit", 10, min_value=1, max_value=50)
    pattern = f"%{query}%"
    return _ok(
        {
            "clients": _fetch_rows(
                """
                SELECT id, name, phone, address
                FROM Clients
                WHERE name LIKE %s OR phone LIKE %s
                ORDER BY name ASC
                LIMIT %s
                """,
                (pattern, pattern, limit),
            ),
            "inventory": _fetch_rows(
                """
                SELECT i.id, i.barcode, i.name, i.status, i.selling_price,
                       c.name AS category_name, mt.name AS metal_type_name
                FROM Inventory i
                LEFT JOIN Categories c ON i.category_id = c.id
                LEFT JOIN MetalTypes mt ON i.metal_type_id = mt.id
                WHERE i.name LIKE %s OR i.barcode LIKE %s
                ORDER BY i.id DESC
                LIMIT %s
                """,
                (pattern, pattern, limit),
            ),
            "suppliers": _fetch_rows(
                """
                SELECT id, name, phone, supplier_type, is_active
                FROM Suppliers
                WHERE name LIKE %s OR phone LIKE %s
                ORDER BY name ASC
                LIMIT %s
                """,
                (pattern, pattern, limit),
            ),
            "sales": _fetch_rows(
                """
                SELECT s.id, s.sale_date, s.final_amount, s.payment_status,
                       c.name AS client_name
                FROM Sales s
                LEFT JOIN Clients c ON s.client_id = c.id
                WHERE CAST(s.id AS CHAR) LIKE %s OR c.name LIKE %s
                ORDER BY s.sale_date DESC
                LIMIT %s
                """,
                (pattern, pattern, limit),
            ),
        },
        q=query,
        limit=limit,
    )


if __name__ == "__main__":
    flask_app.run(debug=True, host="0.0.0.0", port=8000)
