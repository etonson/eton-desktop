"""Core orchestration engine (Context in the Strategy Pattern)."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from gi.repository import Gio, GLib

from . import DEFAULT_MODE, backup, gsettings, paths, sources
from .strategy import ModeRegistry, ModeStrategy


class DesktopEngine:
    """Applies, switches, inspects, and restores ModeStrategy instances."""

    def __init__(self, registry: ModeRegistry | None = None):
        self.registry = registry or ModeRegistry()

    def resolve_mode_name(self, requested: str | None = None) -> str:
        if requested:
            return requested
        active = backup.load_active_state()
        if active and active.get("mode") in self.registry.names():
            return active["mode"]
        return DEFAULT_MODE

    def list_modes(self) -> list[tuple[ModeStrategy, bool, bool]]:
        active = backup.load_active_state()
        active_name = active.get("mode") if active else None
        return [
            (strategy, strategy.name == active_name, strategy.name == DEFAULT_MODE)
            for strategy in self.registry.all()
        ]

    def check(self) -> str:
        if os.getuid() == 0:
            raise RuntimeError("Run as your desktop user, without sudo.")
        required = ["git", "curl", "sha256sum", "gnome-shell", "gnome-extensions", "gtk-update-icon-cache"]
        missing = [name for name in required if shutil.which(name) is None]
        if missing:
            raise RuntimeError("Missing commands: " + ", ".join(missing))
        version = subprocess.check_output(["gnome-shell", "--version"], text=True).strip()
        match = re.search(r"(\d+)\.", version)
        allowed = sources.load_sources()["blur_my_shell"]["shell_versions"]
        if not match or int(match.group(1)) not in allowed:
            raise RuntimeError(f"Unsupported GNOME version for the pinned extension: {version}")
        if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
            raise RuntimeError("Run from a terminal inside your GNOME desktop session.")
        Gio.bus_get_sync(Gio.BusType.SESSION, None)
        shell = gsettings.settings("org.gnome.shell")
        for key in ("enabled-extensions", "disabled-extensions"):
            if not shell.is_writable(key):
                raise RuntimeError(f"Extension management is locked: {key}")
        if shell.get_boolean("disable-user-extensions"):
            raise RuntimeError(
                "User extensions are globally disabled. Enable them in the Extensions app first."
            )
        print(f"Prerequisites OK: {version}; user-scoped installation.")
        return version

    def _validate_gsettings(self, strategy: ModeStrategy) -> list[tuple[str, str, GLib.Variant]]:
        return [
            (schema_id, key, gsettings.parse_value(schema_id, key, text))
            for schema_id, keys in strategy.effective_gsettings().items()
            for key, text in keys.items()
        ]

    def _relinquished(
        self,
        prev_state: dict | None,
        target_keys: set[tuple[str, str]],
        target_extensions: set[str],
    ) -> tuple[list[tuple[str, str]], list[str]]:
        if not prev_state:
            return [], []
        rel_keys = [
            (schema_id, key)
            for schema_id, key in prev_state.get("gsettings", [])
            if (schema_id, key) not in target_keys
        ]
        rel_exts = [
            uuid
            for uuid in prev_state.get("extensions", [])
            if uuid not in target_extensions
        ]
        return rel_keys, rel_exts

    def _wallpaper_is_current(self, strategy: ModeStrategy) -> bool:
        wp = strategy.wallpaper()
        if wp is None:
            return True
        installed = wp.installed_path()
        return installed.is_file() and sources.sha256_file(installed) == wp.sha256

    def _wezterm_is_current(self, strategy: ModeStrategy) -> bool:
        target = paths.wezterm_theme_file()
        rendered = strategy.render_wezterm_theme()
        if rendered is None:
            return not target.exists()
        return target.is_file() and target.read_text(encoding="utf-8") == rendered

    def _shell_stylesheet_is_current(self, strategy: ModeStrategy) -> bool:
        st = strategy.shell_theme()
        if st is None:
            return True
        target = st.installed_stylesheet_path()
        rendered = strategy.render_shell_stylesheet()
        return target.is_file() and target.read_text(encoding="utf-8") == rendered

    def _sync_shell_stylesheet(self, strategy: ModeStrategy) -> bool:
        """Render and write the mode's shell stylesheet. Returns True if file changed."""
        st = strategy.shell_theme()
        if st is None:
            return False
        rendered = strategy.render_shell_stylesheet()
        assert rendered is not None
        target = st.installed_stylesheet_path()
        if target.is_file() and target.read_text(encoding="utf-8") == rendered:
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".css.tmp")
        temp.write_text(rendered, encoding="utf-8")
        os.chmod(temp, 0o644)
        temp.replace(target)
        return True

    def _install_wallpaper(self, strategy: ModeStrategy) -> Path | None:
        """Ensure wallpaper file is installed. Returns path if newly created."""
        wp = strategy.wallpaper()
        if wp is None:
            return None
        installed = wp.installed_path()
        if installed.is_file() and sources.sha256_file(installed) == wp.sha256:
            return None
        existed = installed.exists()
        installed.parent.mkdir(parents=True, exist_ok=True)
        temp = installed.with_suffix(installed.suffix + ".tmp")
        shutil.copyfile(wp.source, temp)
        os.chmod(temp, 0o644)
        temp.replace(installed)
        return None if existed else installed

    def _sync_wezterm_theme(self, strategy: ModeStrategy) -> None:
        target = paths.wezterm_theme_file()
        rendered = strategy.render_wezterm_theme()
        if rendered is None:
            if target.exists():
                target.unlink()
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".tmp")
        temp.write_text(rendered, encoding="utf-8")
        temp.replace(target)

    def _restore_single_key(self, saved: dict, schema_id: str, key: str) -> None:
        for rec_schema, rec_key, text in saved.get("settings", []):
            if rec_schema == schema_id and rec_key == key:
                if text is None:
                    gsettings.reset_value(schema_id, key)
                else:
                    obj = gsettings.settings(schema_id)
                    value = GLib.Variant.parse(obj.get_value(key).get_type(), text, None, None)
                    gsettings.set_value(schema_id, key, value)
                return

    def _restore_single_extension(self, shell: Gio.Settings, saved: dict, uuid: str) -> None:
        state = saved.get("extensions", {}).get(uuid)
        if state is None:
            gsettings.set_membership(shell, "enabled-extensions", False, uuid)
            subprocess.run(["gnome-extensions", "disable", uuid], check=False)
            return
        gsettings.set_membership(shell, "enabled-extensions", state["enabled"], uuid)
        gsettings.set_membership(shell, "disabled-extensions", state["disabled"], uuid)
        cmd = "enable" if state["enabled"] and not state["disabled"] else "disable"
        subprocess.run(["gnome-extensions", cmd, uuid], check=False)

    def apply(
        self,
        mode_name: str | None = None,
        dry_run: bool = False,
        install_missing: bool = False,
    ) -> bool:
        """Apply the chosen mode strategy. Returns True if changes were made."""
        strategy = self.registry.get(self.resolve_mode_name(mode_name))
        strategy.validate_integrity()

        prev_state = backup.load_active_state()
        target_exts = strategy.extensions()

        if dry_run:
            values = self._validate_gsettings(strategy)
            target_keys = {(s, k) for s, k, _ in values}
            rel_keys, rel_exts = self._relinquished(prev_state, target_keys, set(target_exts))
            print(f"Mode: {strategy.name} — {strategy.description}")
            missing = sources.missing_assets(strategy.required_assets())
            if missing:
                print(f"Missing/outdated assets: {', '.join(missing)}")
            for schema_id, key, value in values:
                print(f"  set {schema_id} {key} = {value.print_(True)}")
            for schema_id, key in rel_keys:
                print(f"  restore {schema_id} {key} (relinquished from previous mode)")
            print(f"  enable extensions: {', '.join(target_exts) or '(none)'}")
            if rel_exts:
                print(f"  restore extensions: {', '.join(rel_exts)}")
            wp = strategy.wallpaper()
            if wp is not None:
                print(f"  wallpaper: {wp.source.relative_to(paths.PROJECT)} -> {wp.installed_path()}")
            st = strategy.shell_theme()
            if st is not None:
                print(
                    f"  shell stylesheet: render {st.template} + {st.palette.relative_to(paths.PROJECT)} "
                    f"-> {st.installed_stylesheet_path()}"
                )
            wt = strategy.wezterm()
            if wt is not None:
                print(f"  wezterm theme: write {paths.wezterm_theme_file()}")
            elif paths.wezterm_theme_file().exists():
                print(f"  wezterm theme: remove {paths.wezterm_theme_file()}")
            return False

        self.check()
        assets_changed = False
        if install_missing:
            assets_changed = sources.ensure_assets(strategy.required_assets())
        else:
            missing = sources.missing_assets(strategy.required_assets())
            if missing:
                raise RuntimeError(
                    f"Missing or outdated assets ({', '.join(missing)}). "
                    f"Run ./eton-desktop install {strategy.name} first."
                )

        values = self._validate_gsettings(strategy)
        ordered_keys = [(s, k) for s, k, _ in values]
        target_keys = set(ordered_keys)
        rel_keys, rel_exts = self._relinquished(prev_state, target_keys, set(target_exts))

        shell = gsettings.settings("org.gnome.shell")
        gsettings_match = all(
            gsettings.get_value(schema_id, key).equal(value) for schema_id, key, value in values
        )
        exts_match = all(
            uuid in shell.get_strv("enabled-extensions")
            and uuid not in shell.get_strv("disabled-extensions")
            for uuid in target_exts
        )
        up_to_date = (
            not assets_changed
            and not rel_keys
            and not rel_exts
            and gsettings_match
            and exts_match
            and self._wallpaper_is_current(strategy)
            and self._wezterm_is_current(strategy)
            and self._shell_stylesheet_is_current(strategy)
        )
        if up_to_date:
            if prev_state is None or prev_state.get("mode") != strategy.name:
                backup.save_active_state(strategy.name, ordered_keys, target_exts, strategy.wezterm() is not None)
            print("Already up to date.")
            return False

        created_wp = self._install_wallpaper(strategy)
        backup_path = backup.record_backup(
            ordered_keys,
            target_exts,
            created_files=[created_wp] if created_wp else [],
        )
        saved = backup.load_backup() or {}

        for schema_id, key, value in values:
            gsettings.set_value(schema_id, key, value)
        for schema_id, key in rel_keys:
            self._restore_single_key(saved, schema_id, key)

        was_enabled = set(shell.get_strv("enabled-extensions"))
        css_changed = self._sync_shell_stylesheet(strategy)

        for uuid in target_exts:
            gsettings.set_membership(shell, "enabled-extensions", True, uuid)
            gsettings.set_membership(shell, "disabled-extensions", False, uuid)
        for uuid in rel_exts:
            self._restore_single_extension(shell, saved, uuid)

        gsettings.sync()
        st = strategy.shell_theme()
        for uuid in target_exts:
            if css_changed and st is not None and uuid == st.extension and uuid in was_enabled:
                subprocess.run(["gnome-extensions", "disable", uuid], check=False)
                time.sleep(0.3)
            subprocess.run(["gnome-extensions", "enable", uuid], check=False)

        self._sync_wezterm_theme(strategy)
        backup.save_active_state(strategy.name, ordered_keys, target_exts, strategy.wezterm() is not None)

        print(f"Applied mode '{strategy.name}'. Original values: {backup_path}")
        print("Save your work, then log out and log in if a newly installed extension is not active.")
        return True

    def restore(self) -> None:
        saved = backup.load_backup()
        if saved is None:
            raise RuntimeError(f"No backup found at {paths.backup_file()}.")

        for schema_id, key, text in saved["settings"]:
            if text is None:
                gsettings.reset_value(schema_id, key)
            else:
                obj = gsettings.settings(schema_id)
                value = GLib.Variant.parse(obj.get_value(key).get_type(), text, None, None)
                gsettings.set_value(schema_id, key, value)

        shell = gsettings.settings("org.gnome.shell")
        restored_exts = set(saved["extensions"].keys())
        # Ensure local extensions shipped by this repo are also disabled on v1 backups.
        if paths.EXTENSIONS_DIR.is_dir():
            for entry in paths.EXTENSIONS_DIR.iterdir():
                if entry.is_dir() and entry.name not in restored_exts:
                    gsettings.set_membership(shell, "enabled-extensions", False, entry.name)
                    subprocess.run(["gnome-extensions", "disable", entry.name], check=False)

        for uuid in restored_exts:
            self._restore_single_extension(shell, saved, uuid)

        gsettings.sync()

        wt = paths.wezterm_theme_file()
        if wt.exists():
            wt.unlink()

        wp_root = paths.wallpapers_dir().resolve()
        for file_text in saved.get("created_files", []):
            file_path = Path(file_text)
            if file_path.is_file() and wp_root in file_path.resolve().parents:
                file_path.unlink()

        backup.clear_active_state()
        print("Previous settings restored. Downloaded themes and extensions remain installed.")

    def status(self, mode_name: str | None = None) -> None:
        active = backup.load_active_state()
        resolved_name = self.resolve_mode_name(mode_name)
        strategy = self.registry.get(resolved_name)

        print(f"Active mode: {active['mode'] if active else '(none recorded)'}")
        print(f"Inspecting mode: {strategy.name} — {strategy.description}")
        missing = sources.missing_assets(strategy.required_assets())
        print(f"Assets: {'OK' if not missing else 'missing/outdated: ' + ', '.join(missing)}")
        for schema_id, key, _ in self._validate_gsettings(strategy):
            print(f"  {schema_id} {key}: {gsettings.get_value(schema_id, key).print_(True)}")
        wt = paths.wezterm_theme_file()
        print(f"WezTerm theme file: {wt} ({'present' if wt.exists() else 'absent'})")
        st = strategy.shell_theme()
        if st is not None:
            css_path = st.installed_stylesheet_path()
            css_state = "up to date" if self._shell_stylesheet_is_current(strategy) else "out of date"
            print(f"Shell stylesheet: {css_path} ({css_state})")
        bp = paths.backup_file()
        print(f"Backup: {bp} ({'exists' if bp.exists() else 'not created'})")
        for uuid in strategy.extensions():
            subprocess.run(["gnome-extensions", "info", uuid], check=False)

    def set_value(self, mode_name: str, schema_id: str, key: str, text: str) -> None:
        strategy = self.registry.get(mode_name)
        target = strategy.gsettings_file()
        if target is None:
            raise RuntimeError(f"Mode '{mode_name}' does not have an editable gsettings file.")
        gsettings.parse_value(schema_id, key, text)
        data = json.loads(target.read_text(encoding="utf-8"))
        data.setdefault(schema_id, {})[key] = text
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temp.replace(target)
        print(
            f"[{mode_name}] {schema_id} {key} = {text} "
            f"(saved to {target.relative_to(paths.PROJECT)}; run apply to activate)"
        )

    def render_css(self, mode_name: str | None = None) -> str:
        strategy = self.registry.get(self.resolve_mode_name(mode_name))
        rendered = strategy.render_shell_stylesheet()
        if rendered is None:
            raise RuntimeError(f"Mode '{strategy.name}' does not define a shell_theme.")
        return rendered
