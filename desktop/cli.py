"""Command-line entry point for eton-desktop."""
import argparse
import subprocess
import sys

from gi.repository import GLib

from .engine import DesktopEngine


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="eton-desktop",
        description="Manage GNOME desktop appearance modes via a Strategy Pattern CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List available desktop modes")
    sub.add_parser("check", help="Check GNOME session and required tools")

    p_install = sub.add_parser(
        "install", help="Install required assets for a mode (if needed) and apply it"
    )
    p_install.add_argument("mode", nargs="?", help="Mode name (defaults to active or default mode)")

    p_apply = sub.add_parser("apply", help="Apply or switch to a desktop mode")
    p_apply.add_argument("mode", nargs="?", help="Mode name (defaults to active or default mode)")
    p_apply.add_argument("--dry-run", action="store_true", help="Preview changes without writing")
    p_apply.add_argument(
        "--install",
        action="store_true",
        help="Install missing or outdated assets before applying",
    )

    p_status = sub.add_parser("status", help="Show active mode and current settings")
    p_status.add_argument("mode", nargs="?", help="Mode to inspect (defaults to active or default)")

    sub.add_parser("restore", help="Restore settings captured before the first apply")

    p_set = sub.add_parser("set", help="Edit one GSettings value in a mode's gsettings.json")
    p_set.add_argument("mode", help="Mode name")
    p_set.add_argument("schema", help="GSettings schema id")
    p_set.add_argument("key", help="GSettings key name")
    p_set.add_argument("value", help="GVariant text value")

    p_render = sub.add_parser("render-css", help="Render a mode's shell stylesheet to stdout")
    p_render.add_argument("mode", nargs="?", help="Mode name (defaults to active or default)")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    engine = DesktopEngine()

    try:
        if args.command == "list":
            for strategy, is_active, is_default in engine.list_modes():
                tags = []
                if is_active:
                    tags.append("active")
                if is_default:
                    tags.append("default")
                suffix = f" [{', '.join(tags)}]" if tags else ""
                print(f"{strategy.name}{suffix}\n  {strategy.description}")
        elif args.command == "check":
            engine.check()
        elif args.command == "install":
            engine.apply(args.mode, dry_run=False, install_missing=True)
        elif args.command == "apply":
            engine.apply(args.mode, dry_run=args.dry_run, install_missing=args.install)
        elif args.command == "status":
            engine.status(args.mode)
        elif args.command == "restore":
            engine.restore()
        elif args.command == "set":
            engine.set_value(args.mode, args.schema, args.key, args.value)
        elif args.command == "render-css":
            print(engine.render_css(args.mode), end="")
    except (OSError, RuntimeError, GLib.Error, ValueError, subprocess.SubprocessError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0
