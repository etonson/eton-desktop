"""Backup of pre-eton-desktop settings and tracking of the active mode."""
import json
import os
from pathlib import Path

from . import gsettings, paths
from .sources import blur_my_shell_uuid

BACKUP_FORMAT = 2


def _write_json_atomic(target: Path, payload: dict, mode: int | None = None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        if mode is not None:
            os.chmod(temporary, mode)
        json.dump(payload, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    temporary.replace(target)


def load_backup() -> dict | None:
    path = paths.backup_file()
    if not path.exists():
        return None
    saved = json.loads(path.read_text(encoding="utf-8"))
    fmt = saved.get("format")
    if fmt == 1:
        return {
            "format": BACKUP_FORMAT,
            "settings": list(saved.get("settings", [])),
            "extensions": {
                blur_my_shell_uuid(): {
                    "enabled": bool(saved.get("extension_enabled", False)),
                    "disabled": bool(saved.get("extension_disabled", False)),
                }
            },
            "created_files": [],
        }
    if fmt == BACKUP_FORMAT:
        saved.setdefault("settings", [])
        saved.setdefault("extensions", {})
        saved.setdefault("created_files", [])
        return saved
    raise RuntimeError(f"Unsupported backup format in {path}: {fmt}")


def record_backup(
    keys: list[tuple[str, str]],
    extension_uuids: list[str],
    created_files: list[Path] | None = None,
) -> Path:
    """Append previously unseen keys/extensions/files without overwriting original values."""
    path = paths.backup_file()
    existed = path.exists()
    saved = load_backup() or {
        "format": BACKUP_FORMAT,
        "settings": [],
        "extensions": {},
        "created_files": [],
    }
    changed = not existed

    known_keys = {(schema_id, key) for schema_id, key, _ in saved["settings"]}
    for schema_id, key in keys:
        if (schema_id, key) in known_keys:
            continue
        user_val = gsettings.get_user_value(schema_id, key)
        saved["settings"].append([schema_id, key, user_val.print_(True) if user_val is not None else None])
        known_keys.add((schema_id, key))
        changed = True

    for uuid in extension_uuids:
        if uuid in saved["extensions"]:
            continue
        saved["extensions"][uuid] = gsettings.extension_state(uuid)
        changed = True

    for file_path in created_files or []:
        text_path = str(file_path)
        if text_path not in saved["created_files"]:
            saved["created_files"].append(text_path)
            changed = True

    if changed:
        _write_json_atomic(path, saved, mode=0o600)
    return path


def load_active_state() -> dict | None:
    path = paths.active_mode_file()
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_active_state(
    mode_name: str,
    keys: list[tuple[str, str]],
    extension_uuids: list[str],
    has_wezterm: bool,
) -> Path:
    path = paths.active_mode_file()
    payload = {
        "mode": mode_name,
        "gsettings": [[schema_id, key] for schema_id, key in keys],
        "extensions": list(extension_uuids),
        "has_wezterm": bool(has_wezterm),
    }
    _write_json_atomic(path, payload)
    return path


def clear_active_state() -> None:
    path = paths.active_mode_file()
    if path.exists():
        path.unlink()
