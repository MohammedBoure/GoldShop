"""Persistence and stable identities for discovered UI permissions."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import uuid
from pathlib import Path

from permissions_catalog import get_auto_permissions_registry_path, is_static_permission_key

try:
    from permissions_catalog import invalidate_permission_catalog_cache
except ImportError:  # Backward compatibility with the uncached permission catalog.
    def invalidate_permission_catalog_cache():
        return None


LOGGER = logging.getLogger("JEWELLERY_SYS")

_FINGERPRINTS_FIELD = "identity_fingerprints"
_ALIASES_FIELD = "key_aliases"


def _is_generated_auto_key(key):
    return str(key or "").strip().startswith("auto.")


def _normalise_legacy_auto_key(key):
    key = str(key or "").strip()
    while key.startswith("auto.auto."):
        key = "auto." + key[len("auto.auto."):]
    return key


def _auto_child_key(parent_key, *parts):
    parent_key = str(parent_key or "").strip()
    if not parent_key:
        return ""
    clean_parts = [str(part or "").strip(".") for part in parts if str(part or "").strip(".")]
    prefix = [parent_key] if _is_generated_auto_key(parent_key) else ["auto", parent_key]
    return ".".join(prefix + clean_parts)


def _normalise_legacy_auto_record(record, fallback_key=""):
    record = dict(record or {})
    key = _normalise_legacy_auto_key(record.get("key") or fallback_key)
    if key:
        original_key = str(record.get("key") or fallback_key or "").strip()
        record["key"] = key
        if original_key and original_key != key:
            aliases = [
                str(value)
                for value in (record.get(_ALIASES_FIELD) or [])
                if str(value or "").strip()
            ]
            aliases.append(original_key)
            record[_ALIASES_FIELD] = sorted({value for value in aliases if value != key})

    parent_key = str(record.get("parent_key") or "").strip()
    if parent_key:
        record["parent_key"] = _normalise_legacy_auto_key(parent_key)
    return record


def _fingerprint_from_parts(*parts):
    normalized = [
        re.sub(r"\s+", " ", str(part or "").strip())
        for part in parts
    ]
    if not any(normalized):
        return ""
    return "fp1:" + hashlib.sha1("|".join(normalized).encode("utf-8")).hexdigest()


def _record_identity_fingerprints(record):
    """Build ordered fingerprints used to keep auto-generated keys immutable."""
    record = record or {}
    record_type = str(record.get("record_type") or record.get("control_type") or "")
    control_type = str(record.get("control_type") or record_type)
    parent_key = str(record.get("parent_key") or "")
    scope_module = str(record.get("scope_module") or "")
    scope_class = str(record.get("scope_class") or "")
    object_name = str(record.get("object_name") or "")
    attribute_name = str(record.get("attribute_name") or "")
    context_slug = str(record.get("context_slug") or "")
    source = str(record.get("source") or "")
    label = str(record.get("label") or "")
    column_index = str(record.get("column_index") if record.get("column_index") is not None else "")
    header_label = str(record.get("header_label") or "")

    if record_type == "table_column":
        candidates = [
            (
                "table-column-strict",
                parent_key,
                scope_module,
                scope_class,
                object_name,
                attribute_name,
                column_index,
                header_label,
            ),
            ("table-column-index", parent_key, column_index),
        ]
        if header_label:
            candidates.append(("table-column-label", parent_key, header_label))
        return _unique_fingerprints(candidates)

    candidates = []
    if object_name or attribute_name or column_index or header_label:
        candidates.append(
            ("strict", parent_key, record_type, control_type, scope_module, scope_class, object_name, attribute_name, column_index, header_label)
        )
    if object_name:
        candidates.extend([
            ("parent-context-object", parent_key, record_type, context_slug, scope_module, scope_class, object_name),
            ("parent-source-object", parent_key, record_type, source, object_name),
            ("object", record_type, control_type, scope_module, scope_class, object_name),
            ("source-object", record_type, source, object_name),
        ])
    if attribute_name:
        candidates.extend([
            ("parent-context-attr", parent_key, record_type, context_slug, scope_module, scope_class, attribute_name),
            ("parent-source-attr", parent_key, record_type, source, attribute_name),
            ("attribute", record_type, control_type, scope_module, scope_class, attribute_name),
            ("source-attribute", record_type, source, attribute_name),
        ])
    if column_index:
        candidates.extend([
            ("column-index", parent_key, scope_module, scope_class, object_name, attribute_name, column_index),
            ("column-index-unparented", scope_module, scope_class, object_name, attribute_name, column_index),
        ])
    if header_label:
        candidates.append(("column-label", parent_key, scope_module, scope_class, object_name, attribute_name, header_label))
    if label:
        candidates.extend([
            ("parent-context-label", parent_key, record_type, context_slug, label),
            ("source-label", parent_key, record_type, source, label),
        ])
    return _unique_fingerprints(candidates)


def _unique_fingerprints(candidates):
    fingerprints = []
    seen = set()
    for parts in candidates:
        fingerprint = _fingerprint_from_parts(*parts)
        if fingerprint and fingerprint not in seen:
            fingerprints.append(fingerprint)
            seen.add(fingerprint)
    return fingerprints


def _record_with_identity_fingerprints(record):
    record = dict(record or {})
    existing = [
        str(value)
        for value in (record.get(_FINGERPRINTS_FIELD) or [])
        if str(value or "").strip()
    ]
    merged = []
    seen = set()
    for fingerprint in existing + _record_identity_fingerprints(record):
        if fingerprint and fingerprint not in seen:
            merged.append(fingerprint)
            seen.add(fingerprint)
    record[_FINGERPRINTS_FIELD] = merged
    return record


def _merge_registry_record(previous, current, stable_key, alias_key=None):
    merged = dict(previous or {})
    merged.update(dict(current or {}))
    merged["key"] = stable_key

    aliases = [
        str(value)
        for value in (previous or {}).get(_ALIASES_FIELD, [])
        if str(value or "").strip()
    ]
    for value in (current or {}).get(_ALIASES_FIELD, []):
        value = str(value or "").strip()
        if value:
            aliases.append(value)
    if alias_key and alias_key != stable_key:
        aliases.append(str(alias_key))
    aliases = sorted({value for value in aliases if value and value != stable_key})
    if aliases:
        merged[_ALIASES_FIELD] = aliases

    return _record_with_identity_fingerprints(merged)


class AutoPermissionRegistry:
    """Small JSON registry for permissions discovered from live Qt widgets."""

    def __init__(self, path=None):
        self.path = Path(path) if path else get_auto_permissions_registry_path()
        self._data = None
        self._dirty = False

    def load(self):
        if self._data is not None:
            return self._data

        if not self.path.exists():
            self._data = {"version": 1, "permissions": {}}
            return self._data

        try:
            with self.path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as exc:
            LOGGER.warning("Unable to read auto permission registry: %s", exc)
            data = {}

        permissions = data.get("permissions", {})
        if isinstance(permissions, list):
            permissions = {
                item.get("key"): item
                for item in permissions
                if isinstance(item, dict) and item.get("key")
            }
        if not isinstance(permissions, dict):
            permissions = {}
        else:
            cleaned_permissions = {}
            for key, item in permissions.items():
                key = str(key or "").strip()
                if not key or is_static_permission_key(key):
                    continue
                if not isinstance(item, dict):
                    self._dirty = True
                    continue

                previous_item = item
                item = _normalise_legacy_auto_record(item, key)
                key = str(item.get("key") or key).strip()
                item = _record_with_identity_fingerprints(item)
                if item != previous_item:
                    self._dirty = True
                if not key or is_static_permission_key(key):
                    self._dirty = True
                    continue
                if key in cleaned_permissions and isinstance(cleaned_permissions[key], dict):
                    item = _merge_registry_record(cleaned_permissions[key], item, key)
                    self._dirty = True
                cleaned_permissions[key] = item
            if len(cleaned_permissions) != len(permissions):
                self._dirty = True
            permissions = cleaned_permissions

        self._data = {"version": 1, "permissions": permissions}
        return self._data

    def save(self):
        data = self.load()
        temp_path = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self.path.with_name(
                f"{self.path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
            )
            with temp_path.open("w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False, sort_keys=True)
            temp_path.replace(self.path)
            invalidate_permission_catalog_cache()
            return True
        except Exception as exc:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except Exception:
                    pass
            try:
                with self.path.open("w", encoding="utf-8") as fh:
                    json.dump(data, fh, indent=2, ensure_ascii=False, sort_keys=True)
                invalidate_permission_catalog_cache()
                return True
            except Exception as fallback_exc:
                LOGGER.warning(
                    "Unable to write auto permission registry: %s; fallback failed: %s",
                    exc,
                    fallback_exc,
                )
                return False

    def flush(self):
        if self._dirty and self.save():
            self._dirty = False

    def register(self, record):
        record = _normalise_legacy_auto_record(record)
        key = record.get("key")
        if not key or is_static_permission_key(key):
            return False

        record = _record_with_identity_fingerprints(record)
        data = self.load()
        permissions = data.setdefault("permissions", {})
        previous = permissions.get(key)
        if previous is not None:
            record = _merge_registry_record(previous, record, key)
        if previous == record:
            return True

        permissions[key] = record
        self._dirty = True
        return previous is not None

    def stabilize(self, record):
        """Return record with the first discovered key when identity matches an old record."""
        record = _normalise_legacy_auto_record(record)
        if not record or is_static_permission_key(record.get("key")):
            return record

        current_key = str(record.get("key") or "").strip()
        if not current_key:
            return record

        record = _record_with_identity_fingerprints(record)
        permissions = self.load().setdefault("permissions", {})
        if current_key in permissions:
            stable_record = _merge_registry_record(permissions.get(current_key), record, current_key)
            if permissions.get(current_key) != stable_record:
                permissions[current_key] = stable_record
                self._dirty = True
            return stable_record

        matched_key = self._match_existing_key(record)
        if matched_key:
            stable_key = matched_key
            if matched_key.startswith("auto.auto.") and not current_key.startswith("auto.auto."):
                stable_key = current_key
            stable_record = _merge_registry_record(
                permissions.get(matched_key),
                record,
                stable_key,
                alias_key=matched_key if stable_key == current_key else current_key,
            )
            if stable_key != matched_key:
                permissions.pop(matched_key, None)
            permissions[stable_key] = stable_record
            self._dirty = True
            return stable_record

        return record

    def _match_existing_key(self, record):
        fingerprints = list(record.get(_FINGERPRINTS_FIELD) or [])
        if not fingerprints:
            return ""

        index = {}
        permissions = self.load().get("permissions", {})
        for key, item in permissions.items():
            item_fingerprints = item.get(_FINGERPRINTS_FIELD) or []
            if not item_fingerprints:
                item_fingerprints = _record_identity_fingerprints(item)
            for fingerprint in item_fingerprints:
                index.setdefault(str(fingerprint), set()).add(str(key))

        for fingerprint in fingerprints:
            matches = index.get(str(fingerprint), set())
            if len(matches) == 1:
                return next(iter(matches))
        return ""

    def contains(self, key):
        return key in self.load().get("permissions", {})

    def get(self, key):
        return self.load().get("permissions", {}).get(key)
