"""Unit tests for eton-desktop's Strategy Pattern engine, modes, and schemas.

Run from the project root: python3 -m unittest discover tests -v
"""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from gi.repository import GLib

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from desktop import backup, cli, gsettings, paths, sources, theme  # noqa: E402
from desktop.engine import DesktopEngine  # noqa: E402
from desktop.strategy import ModeRegistry, ModeStrategy  # noqa: E402

APPS = "org.gnome.shell.extensions.blur-my-shell.applications"


def has_schema(schema_id: str) -> bool:
    try:
        gsettings.settings(schema_id)
    except RuntimeError:
        return False
    return True


class FakeVariant:
    """Minimal GLib.Variant-compatible wrapper for isolated unit tests."""

    def __init__(self, text: str):
        self.text = text

    def print_(self, _type_annotate: bool) -> str:
        return self.text

    def equal(self, other) -> bool:
        return isinstance(other, FakeVariant) and self.text == other.text

    def get_type(self):
        return None


class FakeShell:
    def __init__(self, enabled=None, disabled=None):
        self.lists = {
            "enabled-extensions": list(enabled or []),
            "disabled-extensions": list(disabled or []),
        }

    def get_strv(self, key: str) -> list[str]:
        return list(self.lists[key])

    def set_strv(self, key: str, values: list[str]) -> bool:
        self.lists[key] = list(values)
        return True


class FakeGSettingsStore:
    """In-memory replacement for desktop.gsettings during isolated engine tests."""

    def __init__(self, initial_values=None, enabled_extensions=None):
        # Defaults represent system defaults when user value is None.
        self.defaults: dict[tuple[str, str], str] = {
            ("org.gnome.desktop.interface", "color-scheme"): "'default'",
            ("org.gnome.desktop.interface", "icon-theme"): "'Frost'",
            ("org.gnome.desktop.background", "picture-uri"): "'file:///usr/share/backgrounds/default.jpg'",
            ("org.gnome.desktop.background", "picture-uri-dark"): "'file:///usr/share/backgrounds/default-dark.jpg'",
            ("org.gnome.desktop.background", "picture-options"): "'zoom'",
        }
        self.user_values: dict[tuple[str, str], str | None] = dict(initial_values or {})
        self.shell = FakeShell(enabled=enabled_extensions)

    def settings(self, schema_id: str):
        if schema_id == "org.gnome.shell":
            return self.shell

        class _Obj:
            def __init__(self, store, sid):
                self._store = store
                self._sid = sid

            def get_value(self, key):
                return self._store.get_value(self._sid, key)

        return _Obj(self, schema_id)

    def parse_value(self, _schema_id: str, _key: str, text: str) -> FakeVariant:
        return FakeVariant(text)

    def get_value(self, schema_id: str, key: str) -> FakeVariant:
        val = self.user_values.get((schema_id, key))
        if val is None:
            val = self.defaults.get((schema_id, key), "''")
        return FakeVariant(val)

    def get_user_value(self, schema_id: str, key: str):
        val = self.user_values.get((schema_id, key))
        return FakeVariant(val) if val is not None else None

    def set_value(self, schema_id: str, key: str, value: FakeVariant) -> None:
        self.user_values[(schema_id, key)] = value.text

    def reset_value(self, schema_id: str, key: str) -> None:
        self.user_values.pop((schema_id, key), None)

    def extension_state(self, uuid: str) -> dict:
        return {
            "enabled": uuid in self.shell.get_strv("enabled-extensions"),
            "disabled": uuid in self.shell.get_strv("disabled-extensions"),
        }


class ModeDiscoveryAndManifestTest(unittest.TestCase):
    def test_discovers_all_four_modes(self):
        registry = ModeRegistry()
        self.assertEqual(registry.names(), ["classic-dark", "forest-glass", "forest-retreat", "liquid-glass"])

    def test_unknown_mode_raises_helpful_error(self):
        registry = ModeRegistry()
        with self.assertRaisesRegex(RuntimeError, "Unknown mode 'nope'"):
            registry.get("nope")

    def test_can_register_custom_strategy(self):
        class CustomStrategy(ModeStrategy):
            @property
            def name(self):
                return "custom-test"

            @property
            def description(self):
                return "Custom programmatic strategy"

            def required_assets(self):
                return []

            def extensions(self):
                return []

            def raw_gsettings(self):
                return {}

        registry = ModeRegistry()
        registry.register(CustomStrategy())
        self.assertIn("custom-test", registry.names())
        self.assertEqual(registry.get("custom-test").description, "Custom programmatic strategy")

    def test_all_modes_have_valid_manifests_and_assets(self):
        registry = ModeRegistry()
        known_sources = set(sources.load_sources().keys())
        for strategy in registry.all():
            strategy.validate_integrity()
            for asset in strategy.required_assets():
                self.assertTrue(
                    asset in known_sources or sources.is_local_extension(asset),
                    f"Unknown asset '{asset}' in mode '{strategy.name}'",
                )
            for schema_id, keys in strategy.effective_gsettings().items():
                for key, text in keys.items():
                    self.assertIsInstance(text, str, f"{strategy.name}: {schema_id} {key} must be str")

    def test_forest_retreat_wezterm_theme_renders(self):
        strategy = ModeRegistry().get("forest-retreat")
        rendered = strategy.render_wezterm_theme()
        self.assertIsNotNone(rendered)
        self.assertIn("Managed by eton-desktop (mode: forest-retreat)", rendered)
        self.assertIn("window_background_opacity = 0.96", rendered)
        self.assertIn('background = "#2D353B"', rendered)

    def test_shell_theme_tokens_and_macros_render_valid_st_css(self):
        registry = ModeRegistry()
        forest = registry.get("forest-glass")
        forest_css = forest.render_shell_stylesheet()
        self.assertIsNotNone(forest_css)
        theme.validate_st_css(forest_css)
        self.assertIn("rgba(15, 26, 20, 0.41)", forest_css)
        self.assertIn("rgba(86, 88, 74, 0.41)", forest_css)
        self.assertIn("rgba(28, 46, 37, 0.40)", forest_css)
        self.assertIn("#panelBox #panel.light-panel {\n  background-color: rgba(238, 244, 239, 0.88) !important;", forest_css)
        self.assertIn("#panelBox #panel.dark-panel {\n  background-color: rgba(18, 31, 24, 0.88) !important;", forest_css)
        self.assertIn(
            ".bms-popup-background-light .popup-menu-content.datemenu-popover,\n"
            ".bms-popup-surface-light .popup-menu-content.datemenu-popover",
            forest_css,
        )
        self.assertIn(
            ".bms-popup-background-dark .popup-menu-content.datemenu-popover,\n"
            ".bms-popup-surface-dark .popup-menu-content.datemenu-popover",
            forest_css,
        )
        self.assertIn(
            ".blurred-overview.overview-components-dark #overviewGroup .search-section-content StLabel",
            forest_css,
        )
        self.assertIn(
            ".blurred-overview.overview-components-transparent #overviewGroup .search-entry",
            forest_css,
        )

        liquid = registry.get("liquid-glass")
        liquid_css = liquid.render_shell_stylesheet()
        self.assertIsNotNone(liquid_css)
        theme.validate_st_css(liquid_css)
        self.assertIn("color: #222222 !important;", liquid_css)
        self.assertNotIn("rgba(15, 26, 20", liquid_css)

        classic = registry.get("classic-dark")
        self.assertIsNone(classic.render_shell_stylesheet())

    def test_theme_rejects_undefined_token_and_css_vars(self):
        with self.assertRaisesRegex(RuntimeError, "Unknown color primitive"):
            theme.resolve_tokens({"primitives": {}, "semantics": {"bg": "rgba(missing, 0.5)"}})
        with self.assertRaisesRegex(RuntimeError, "Custom Properties"):
            theme.validate_st_css("#panel { color: var(--fg); }")
        with self.assertRaisesRegex(RuntimeError, "CSS Color 4"):
            theme.validate_st_css("#panel { color: rgb(18 31 24 / 0.5); }")


class EngineSwitchAndRestoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = {
            "XDG_DATA_HOME": str(self.root / "data"),
            "XDG_STATE_HOME": str(self.root / "state"),
        }
        self.env_patch = mock.patch.dict(os.environ, self.env, clear=False)
        self.env_patch.start()
        self.store = FakeGSettingsStore(
            initial_values={("org.gnome.desktop.interface", "icon-theme"): "'Frost'"},
            enabled_extensions=[],
        )

    def tearDown(self):
        self.env_patch.stop()
        self.tmp.cleanup()

    def _patched_engine(self):
        engine = DesktopEngine()
        patches = [
            mock.patch.object(engine, "check", return_value="GNOME Shell 50.0"),
            mock.patch.object(sources, "missing_assets", return_value=[]),
            mock.patch.object(sources, "ensure_assets", return_value=False),
            mock.patch.object(gsettings, "settings", side_effect=self.store.settings),
            mock.patch.object(gsettings, "parse_value", side_effect=self.store.parse_value),
            mock.patch.object(gsettings, "get_value", side_effect=self.store.get_value),
            mock.patch.object(gsettings, "get_user_value", side_effect=self.store.get_user_value),
            mock.patch.object(gsettings, "set_value", side_effect=self.store.set_value),
            mock.patch.object(gsettings, "reset_value", side_effect=self.store.reset_value),
            mock.patch.object(gsettings, "extension_state", side_effect=self.store.extension_state),
            mock.patch.object(gsettings, "sync"),
            mock.patch.object(GLib.Variant, "parse", side_effect=lambda _t, text, *_a: FakeVariant(text)),
            mock.patch.object(subprocess, "run"),
        ]
        return engine, patches

    def test_apply_idempotency_mode_switch_and_restore(self):
        engine, patches = self._patched_engine()
        for p in patches:
            p.start()
        try:
            # 1. Apply forest-retreat
            buf = io.StringIO()
            with redirect_stdout(buf):
                changed = engine.apply("forest-retreat")
            self.assertTrue(changed)
            self.assertEqual(
                self.store.get_value("org.gnome.desktop.interface", "color-scheme").text,
                "'prefer-dark'",
            )
            self.assertEqual(
                self.store.get_value("org.gnome.desktop.interface", "icon-theme").text,
                "'Tela-dark'",
            )
            self.assertTrue(paths.wezterm_theme_file().is_file())
            installed_wp = paths.wallpapers_dir() / "rowan-heuvel-misty-lake.jpg"
            self.assertTrue(installed_wp.is_file())
            self.assertIn("blur-my-shell@aunetx", self.store.shell.get_strv("enabled-extensions"))
            self.assertNotIn("panel-text@eton-desktop", self.store.shell.get_strv("enabled-extensions"))

            # 2. Re-applying forest-retreat is a no-op
            buf = io.StringIO()
            with redirect_stdout(buf):
                changed_again = engine.apply("forest-retreat")
            self.assertFalse(changed_again)
            self.assertIn("Already up to date.", buf.getvalue())

            # 3. Switch forest-retreat -> forest-glass renders forest frosted CSS & keeps WezTerm
            buf = io.StringIO()
            with redirect_stdout(buf):
                switched_fg = engine.apply("forest-glass")
            self.assertTrue(switched_fg)
            # Relinquished keys restored to original pre-eton-desktop state
            self.assertIsNone(self.store.get_user_value("org.gnome.desktop.interface", "color-scheme"))
            self.assertEqual(
                self.store.get_value("org.gnome.desktop.interface", "icon-theme").text,
                "'Frost'",
            )
            self.assertIsNone(self.store.get_user_value("org.gnome.desktop.background", "picture-uri"))
            self.assertIn("panel-text@eton-desktop", self.store.shell.get_strv("enabled-extensions"))
            installed_css = paths.extension_dir("panel-text@eton-desktop") / "stylesheet.css"
            self.assertTrue(installed_css.is_file())
            self.assertIn("mode: forest-glass", installed_css.read_text(encoding="utf-8"))
            self.assertTrue(paths.wezterm_theme_file().is_file())

            # Re-applying forest-glass is idempotent
            buf = io.StringIO()
            with redirect_stdout(buf):
                changed_fg_again = engine.apply("forest-glass")
            self.assertFalse(changed_fg_again)
            self.assertIn("Already up to date.", buf.getvalue())

            # 4. Switch forest-glass -> liquid-glass re-renders neutral CSS & removes WezTerm override
            buf = io.StringIO()
            with redirect_stdout(buf):
                switched = engine.apply("liquid-glass")
            self.assertTrue(switched)
            self.assertEqual(
                self.store.get_value("org.gnome.shell.extensions.blur-my-shell.panel", "pipeline").text,
                "'pipeline_liquid_glass'",
            )
            self.assertIn("panel-text@eton-desktop", self.store.shell.get_strv("enabled-extensions"))
            self.assertIn("mode: liquid-glass", installed_css.read_text(encoding="utf-8"))
            self.assertFalse(paths.wezterm_theme_file().exists())

            # 5. Switch liquid-glass -> classic-dark disables relinquished panel-text extension
            buf = io.StringIO()
            with redirect_stdout(buf):
                engine.apply("classic-dark")
            self.assertNotIn("panel-text@eton-desktop", self.store.shell.get_strv("enabled-extensions"))
            self.assertEqual(
                self.store.get_value("org.gnome.shell.extensions.blur-my-shell.panel", "pipeline").text,
                "'pipeline_default'",
            )

            # 6. Full restore brings everything back to original state
            buf = io.StringIO()
            with redirect_stdout(buf):
                engine.restore()
            self.assertIsNone(self.store.get_user_value("org.gnome.desktop.interface", "color-scheme"))
            self.assertEqual(
                self.store.get_value("org.gnome.desktop.interface", "icon-theme").text,
                "'Frost'",
            )
            self.assertEqual(self.store.shell.get_strv("enabled-extensions"), [])
            self.assertFalse(installed_wp.exists())
            self.assertFalse(paths.active_mode_file().exists())
        finally:
            for p in reversed(patches):
                p.stop()

    def test_v1_backup_compatibility_preserves_original_values(self):
        v1_backup = {
            "format": 1,
            "settings": [
                ["org.gnome.desktop.interface", "color-scheme", "'prefer-dark'"],
                ["org.gnome.desktop.interface", "icon-theme", "'Yaru-prussiangreen-dark'"],
            ],
            "extension_enabled": False,
            "extension_disabled": False,
        }
        paths.state_dir().mkdir(parents=True, exist_ok=True)
        paths.backup_file().write_text(json.dumps(v1_backup), encoding="utf-8")

        engine, patches = self._patched_engine()
        for p in patches:
            p.start()
        try:
            with redirect_stdout(io.StringIO()):
                engine.apply("liquid-glass")
                engine.restore()
            self.assertEqual(
                self.store.get_value("org.gnome.desktop.interface", "color-scheme").text,
                "'prefer-dark'",
            )
            self.assertEqual(
                self.store.get_value("org.gnome.desktop.interface", "icon-theme").text,
                "'Yaru-prussiangreen-dark'",
            )
        finally:
            for p in reversed(patches):
                p.stop()

    def test_dry_run_makes_no_writes(self):
        engine, patches = self._patched_engine()
        for p in patches:
            p.start()
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                changed = engine.apply("forest-retreat", dry_run=True)
            self.assertFalse(changed)
            self.assertIn("Mode: forest-retreat", buf.getvalue())
            self.assertFalse(paths.backup_file().exists())
            self.assertFalse(paths.wezterm_theme_file().exists())
            self.assertFalse(paths.active_mode_file().exists())
        finally:
            for p in reversed(patches):
                p.stop()

    def test_cli_list_succeeds(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["list"])
        self.assertEqual(rc, 0)
        output = buf.getvalue()
        for mode in ("forest-glass", "liquid-glass", "forest-retreat", "classic-dark"):
            self.assertIn(mode, output)

    def test_cli_render_css_succeeds(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["render-css", "forest-glass"])
        self.assertEqual(rc, 0)
        self.assertIn("mode: forest-glass", buf.getvalue())


@unittest.skipUnless(has_schema(APPS), "Blur my Shell schemas are not installed")
class LiveSchemaTest(unittest.TestCase):
    def test_all_modes_match_installed_schemas(self):
        engine = DesktopEngine()
        for strategy in engine.registry.all():
            for schema_id, keys in strategy.effective_gsettings().items():
                for key, text in keys.items():
                    self.assertIsNotNone(gsettings.parse_value(schema_id, key, text))

    def test_unknown_key_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "Unknown key"):
            gsettings.parse_value(APPS, "no-such-key", "1")

    def test_out_of_range_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "out of range"):
            gsettings.parse_value("org.gnome.desktop.interface", "color-scheme", "'bogus'")

    def test_wrong_type_is_rejected(self):
        with self.assertRaises(GLib.Error):
            gsettings.parse_value(APPS, "opacity", "'high'")

    def test_set_updates_only_target_mode_gsettings(self):
        with tempfile.TemporaryDirectory() as directory:
            modes_copy = Path(directory) / "modes"
            shutil.copytree(paths.MODES_DIR, modes_copy)
            engine = DesktopEngine(registry=ModeRegistry(modes_dir=modes_copy))
            with mock.patch.object(paths, "PROJECT", Path(directory)), redirect_stdout(io.StringIO()):
                engine.set_value("liquid-glass", APPS, "opacity", "200")
            updated = json.loads((modes_copy / "liquid-glass/gsettings.json").read_text())
            self.assertEqual(updated[APPS]["opacity"], "200")
            self.assertFalse((modes_copy / "liquid-glass/gsettings.tmp").exists())


if __name__ == "__main__":
    unittest.main()
