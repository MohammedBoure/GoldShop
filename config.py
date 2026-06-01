import copy
import json
import logging
import sys
from pathlib import Path


logger = logging.getLogger(__name__)

def _app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = _app_root()
CONFIG_FILE = BASE_DIR / "config.json"

DEFAULT_PRINT_SETTINGS = {
    "default": {
        "page_width_pixels": 576,
        "center_x": 288,
        "margin": 20,
        "line_spacing": 10,
        "bottom_margin": 50,
        "extra_bottom_feed_pixels": 100,
        "fonts": {
            "title": {"name": "Tahoma", "height": 36, "weight": 700},
            "normal_bold": {"name": "Tahoma", "height": 28, "weight": 700},
            "normal": {"name": "Tahoma", "height": 26, "weight": 400},
            "small": {"name": "Tahoma", "height": 22, "weight": 400},
        },
    },
    "compact": {
        "page_width_pixels": 576,
        "center_x": 288,
        "margin": 5,
        "line_spacing": 5,
        "bottom_margin": 15,
        "extra_bottom_feed_pixels": 30,
        "fonts": {
            "title": {"name": "Tahoma", "height": 30, "weight": 700},
            "normal_bold": {"name": "Tahoma", "height": 24, "weight": 700},
            "normal": {"name": "Tahoma", "height": 22, "weight": 400},
            "small": {"name": "Tahoma", "height": 18, "weight": 400},
        },
    },
    "xprinter365b": {
        "page_width_pixels": 566,
        "center_x": 283,
        "margin": 0,
        "line_spacing": 8,
        "bottom_margin": 40,
        "extra_bottom_feed_pixels": 70,
        "fonts": {
            "title": {"name": "Tahoma", "height": 34, "weight": 700},
            "normal_bold": {"name": "Tahoma", "height": 26, "weight": 700},
            "normal": {"name": "Tahoma", "height": 24, "weight": 400},
            "small": {"name": "Tahoma", "height": 20, "weight": 400},
        },
    },
}

DEFAULT_CONFIG = {
    "languages": {},
    "print_settings": DEFAULT_PRINT_SETTINGS,
    "auto_virtual_keyboard_enabled": False,
    "auto_virtual_keyboard_targets": {
        "line_edit": True,
        "text_edit": True,
        "spin_box": False,
        "editable_combo": False,
        "combo_box": False,
    },
}


def get_config_path() -> Path:
    return CONFIG_FILE


def _merge_dict(defaults: dict, data: dict) -> dict:
    merged = copy.deepcopy(defaults)
    for key, value in (data or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_dict(merged[key], value)
        else:
            merged[key] = value
    return merged


def _write_default_config() -> None:
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with CONFIG_FILE.open("w", encoding="utf-8") as file:
        json.dump(DEFAULT_CONFIG, file, indent=4, ensure_ascii=False)


def load_full_config() -> dict:
    if not CONFIG_FILE.exists():
        try:
            _write_default_config()
            logger.info("config.json was missing and has been created with default settings.")
        except OSError as exc:
            logger.warning(f"Could not create config.json, using in-memory defaults: {exc}")
            return copy.deepcopy(DEFAULT_CONFIG)

    try:
        with CONFIG_FILE.open("r", encoding="utf-8") as file:
            return _merge_dict(DEFAULT_CONFIG, json.load(file))
    except json.JSONDecodeError as exc:
        logger.error(f"Invalid config.json, using default settings until it is fixed: {exc}")
        return copy.deepcopy(DEFAULT_CONFIG)
    except OSError as exc:
        logger.warning(f"Could not read config.json, using default settings: {exc}")
        return copy.deepcopy(DEFAULT_CONFIG)


def load_config():
    data = load_full_config()
    logger.info("config.json settings loaded.")
    return data.get("languages", {}), data.get("print_settings", copy.deepcopy(DEFAULT_PRINT_SETTINGS))


languages, print_settings = load_config()


def reload_config():
    global languages, print_settings
    languages, print_settings = load_config()
    logger.info("Configuration reloaded.")
