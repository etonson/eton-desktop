"""GSettings schema validation, reads, writes, and GNOME extension membership."""
from pathlib import Path

from gi.repository import Gio, GLib

from . import paths
from .sources import blur_my_shell_uuid


def settings(schema_id: str) -> Gio.Settings:
    source = Gio.SettingsSchemaSource.get_default()
    schemas = paths.extension_dir(blur_my_shell_uuid()) / "schemas"
    if (schemas / "gschemas.compiled").exists():
        source = Gio.SettingsSchemaSource.new_from_directory(str(schemas), source, False)
    schema = source.lookup(schema_id, True)
    if schema is None:
        raise RuntimeError(f"Missing schema {schema_id}. Run ./eton-desktop install first.")
    return Gio.Settings.new_full(schema, None, None)


def parse_value(schema_id: str, key: str, text: str) -> GLib.Variant:
    """Parse a GVariant text value and check it against the installed schema."""
    obj = settings(schema_id)
    schema = obj.props.settings_schema
    if not schema.has_key(key):
        raise RuntimeError(f"Unknown key: {schema_id} {key}")
    schema_key = schema.get_key(key)
    value = GLib.Variant.parse(schema_key.get_value_type(), text, None, None)
    if not schema_key.range_check(value):
        raise RuntimeError(f"Value out of range: {schema_id} {key}")
    if not obj.is_writable(key):
        raise RuntimeError(f"Setting is locked: {schema_id} {key}")
    return value


def get_value(schema_id: str, key: str) -> GLib.Variant:
    return settings(schema_id).get_value(key)


def get_user_value(schema_id: str, key: str):
    return settings(schema_id).get_user_value(key)


def set_value(schema_id: str, key: str, value: GLib.Variant) -> None:
    if not settings(schema_id).set_value(key, value):
        raise RuntimeError(f"Could not write {schema_id} {key}")


def reset_value(schema_id: str, key: str) -> None:
    settings(schema_id).reset(key)


def set_membership(shell: Gio.Settings, key: str, present: bool, uuid: str) -> None:
    members = list(shell.get_strv(key))
    if present and uuid not in members:
        members.append(uuid)
    elif not present:
        members = [item for item in members if item != uuid]
    if not shell.set_strv(key, members):
        raise RuntimeError(f"Could not update {key}")


def extension_state(uuid: str) -> dict:
    shell = settings("org.gnome.shell")
    return {
        "enabled": uuid in shell.get_strv("enabled-extensions"),
        "disabled": uuid in shell.get_strv("disabled-extensions"),
    }


def sync() -> None:
    Gio.Settings.sync()


def wallpaper_gsettings(installed_path: Path, options: str = "zoom") -> dict[str, dict[str, str]]:
    uri = installed_path.resolve().as_uri()
    quoted_uri = f"'{uri}'"
    quoted_options = f"'{options}'"
    return {
        "org.gnome.desktop.background": {
            "picture-uri": quoted_uri,
            "picture-uri-dark": quoted_uri,
            "picture-options": quoted_options,
        }
    }
