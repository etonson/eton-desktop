"""Filesystem paths used by eton-desktop."""
import os
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT / "config"
SOURCES_FILE = CONFIG_DIR / "sources.json"
EXTENSIONS_DIR = PROJECT / "extensions"
MODES_DIR = PROJECT / "modes"
THEMES_DIR = PROJECT / "themes"


def data_dir() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share")))


def state_dir() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state"))) / "eton-desktop"


def backup_file() -> Path:
    return state_dir() / "previous-settings.json"


def active_mode_file() -> Path:
    return state_dir() / "active-mode.json"


def wezterm_theme_file() -> Path:
    return state_dir() / "wezterm-theme.lua"


def wallpapers_dir() -> Path:
    return data_dir() / "eton-desktop/wallpapers"


def extension_dir(uuid: str) -> Path:
    return data_dir() / "gnome-shell/extensions" / uuid
