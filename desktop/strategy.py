"""Strategy interface and registry for desktop appearance modes."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
from pathlib import Path

from . import gsettings, paths, sources, theme


@dataclass(frozen=True)
class WallpaperSpec:
    source: Path
    sha256: str
    options: str = "zoom"

    def installed_path(self) -> Path:
        return paths.wallpapers_dir() / self.source.name


@dataclass(frozen=True)
class WezTermSpec:
    source: Path


@dataclass(frozen=True)
class ShellThemeSpec:
    extension: str
    template: str
    palette: Path

    def installed_stylesheet_path(self) -> Path:
        return paths.extension_dir(self.extension) / "stylesheet.css"


class ModeStrategy(ABC):
    """Abstract strategy representing one cohesive desktop appearance mode."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique mode identifier (e.g. 'liquid-glass')."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable summary of the mode."""

    @abstractmethod
    def required_assets(self) -> list[str]:
        """Asset identifiers required before applying (from config/sources.json or extensions/)."""

    @abstractmethod
    def extensions(self) -> list[str]:
        """GNOME Shell extension UUIDs enabled by this mode."""

    @abstractmethod
    def raw_gsettings(self) -> dict[str, dict[str, str]]:
        """Mapping of schema_id -> {key: GVariant text} managed by this mode."""

    def wallpaper(self) -> WallpaperSpec | None:
        return None

    def wezterm(self) -> WezTermSpec | None:
        return None

    def shell_theme(self) -> ShellThemeSpec | None:
        return None

    def gsettings_file(self) -> Path | None:
        return None

    def validate_integrity(self) -> None:
        wp = self.wallpaper()
        if wp is not None:
            if not wp.source.is_file():
                raise RuntimeError(f"Wallpaper asset missing for mode '{self.name}': {wp.source}")
            actual = sources.sha256_file(wp.source)
            if actual != wp.sha256:
                raise RuntimeError(
                    f"Wallpaper checksum mismatch for mode '{self.name}': "
                    f"expected {wp.sha256}, got {actual}"
                )
        wt = self.wezterm()
        if wt is not None and not wt.source.is_file():
            raise RuntimeError(f"WezTerm theme file missing for mode '{self.name}': {wt.source}")
        st = self.shell_theme()
        if st is not None:
            self.render_shell_stylesheet()

    def effective_gsettings(self) -> dict[str, dict[str, str]]:
        merged: dict[str, dict[str, str]] = {
            schema_id: dict(keys) for schema_id, keys in self.raw_gsettings().items()
        }
        wp = self.wallpaper()
        if wp is not None:
            for schema_id, keys in gsettings.wallpaper_gsettings(wp.installed_path(), wp.options).items():
                merged.setdefault(schema_id, {}).update(keys)
        return merged

    def render_wezterm_theme(self) -> str | None:
        wt = self.wezterm()
        if wt is None:
            return None
        header = f"-- Managed by eton-desktop (mode: {self.name}). Do not edit by hand.\n"
        return header + wt.source.read_text(encoding="utf-8")

    def render_shell_stylesheet(self) -> str | None:
        st = self.shell_theme()
        if st is None:
            return None
        return theme.render_shell_theme(st.template, st.palette, self.name)


class FileModeStrategy(ModeStrategy):
    """Concrete strategy loaded declaratively from a directory under modes/<name>/."""

    def __init__(self, mode_dir: Path):
        self._dir = mode_dir
        manifest_path = mode_dir / "mode.json"
        if not manifest_path.is_file():
            raise RuntimeError(f"Missing mode manifest: {manifest_path}")
        self._manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self._name = self._manifest["name"]
        if self._name != mode_dir.name:
            raise RuntimeError(f"Mode name '{self._name}' does not match directory '{mode_dir.name}'")
        self._description = self._manifest["description"]
        self._required_assets = list(self._manifest.get("required_assets", []))
        self._extensions = list(self._manifest.get("extensions", []))
        self._gsettings_path = mode_dir / self._manifest.get("gsettings", "gsettings.json")

        wp = self._manifest.get("wallpaper")
        self._wallpaper = (
            WallpaperSpec(
                source=mode_dir / wp["source"],
                sha256=wp["sha256"],
                options=wp.get("options", "zoom"),
            )
            if wp
            else None
        )
        wt = self._manifest.get("wezterm")
        self._wezterm = WezTermSpec(source=mode_dir / wt["source"]) if wt else None
        st = self._manifest.get("shell_theme")
        self._shell_theme = (
            ShellThemeSpec(
                extension=st["extension"],
                template=st["template"],
                palette=mode_dir / st["palette"],
            )
            if st
            else None
        )

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return self._description

    def required_assets(self) -> list[str]:
        return list(self._required_assets)

    def extensions(self) -> list[str]:
        return list(self._extensions)

    def gsettings_file(self) -> Path:
        return self._gsettings_path

    def raw_gsettings(self) -> dict[str, dict[str, str]]:
        return json.loads(self._gsettings_path.read_text(encoding="utf-8"))

    def wallpaper(self) -> WallpaperSpec | None:
        return self._wallpaper

    def wezterm(self) -> WezTermSpec | None:
        return self._wezterm

    def shell_theme(self) -> ShellThemeSpec | None:
        return self._shell_theme


class ModeRegistry:
    """Discovers file-based strategies and allows registering custom strategies."""

    def __init__(self, modes_dir: Path | None = None):
        self._modes_dir = modes_dir or paths.MODES_DIR
        self._strategies: dict[str, ModeStrategy] = {}
        self.discover()

    def discover(self) -> None:
        if not self._modes_dir.is_dir():
            return
        for entry in sorted(self._modes_dir.iterdir()):
            if entry.is_dir() and (entry / "mode.json").is_file():
                strategy = FileModeStrategy(entry)
                self._strategies[strategy.name] = strategy

    def register(self, strategy: ModeStrategy) -> None:
        self._strategies[strategy.name] = strategy

    def names(self) -> list[str]:
        return sorted(self._strategies)

    def all(self) -> list[ModeStrategy]:
        return [self._strategies[name] for name in self.names()]

    def get(self, name: str) -> ModeStrategy:
        if name not in self._strategies:
            available = ", ".join(self.names()) or "(none)"
            raise RuntimeError(f"Unknown mode '{name}'. Available modes: {available}")
        return self._strategies[name]
