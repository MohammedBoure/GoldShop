from __future__ import annotations

import hashlib
from config import load_settings, save_settings


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def set_password(password: str) -> None:
    settings = load_settings()
    settings["passwordHash"] = hash_password(password) if password else ""
    save_settings(settings)


def verify_password(password: str) -> bool:
    settings = load_settings()
    stored = settings.get("passwordHash", "")
    return not stored or stored == hash_password(password)
