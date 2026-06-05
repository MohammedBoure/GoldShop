from __future__ import annotations

import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RUNTIME_DIR = BASE_DIR / "runtime"
RUNTIME_DIR.mkdir(exist_ok=True)
SETTINGS_FILE = RUNTIME_DIR / "btp_settings.json"
BACKUP_DIR = BASE_DIR / "backups"
BACKUP_DIR.mkdir(exist_ok=True)

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "root")
DB_NAME = os.getenv("DB_NAME", "btp_mini_pyside")

APP_NAME = "مدير الأعمال"
DEFAULT_COMPANY_NAME = "مؤسسة بوطويل لبيع مواد البناء"
DEFAULT_COMPANY_ADDRESS = "جيجل، الشقفة، مزوارة"
DEFAULT_COMPANY_PHONE = "0660091466"
DEFAULT_PRINTER = "XP-80C"
DEFAULT_PRINT_THEME = "default"
DEFAULT_LANGUAGE = "ar"

DEFAULT_SETTINGS = {
    "theme": "light",
    "companyName": DEFAULT_COMPANY_NAME,
    "companyAddress": DEFAULT_COMPANY_ADDRESS,
    "companyPhone": DEFAULT_COMPANY_PHONE,
    "printerName": DEFAULT_PRINTER,
    "printTheme": DEFAULT_PRINT_THEME,
    "printLanguage": DEFAULT_LANGUAGE,
    "passwordHash": "",
    "showSensitive": False,
}


def load_settings() -> dict:
    if not SETTINGS_FILE.exists():
        save_settings(DEFAULT_SETTINGS.copy())
        return DEFAULT_SETTINGS.copy()
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    merged = DEFAULT_SETTINGS.copy()
    merged.update(data)
    return merged


def save_settings(settings: dict) -> None:
    merged = DEFAULT_SETTINGS.copy()
    merged.update(settings)
    SETTINGS_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
