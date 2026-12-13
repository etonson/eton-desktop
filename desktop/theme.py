"""Pure-Python two-layer Design Tokens and selector-expansion CSS renderer for GNOME Shell (St)."""
from __future__ import annotations

import json
from pathlib import Path
import re

from . import paths

_HEX_RE = re.compile(r"^#([0-9a-fA-F]{6})$")
_RGBA_CALL_RE = re.compile(r"rgba\(\s*([a-zA-Z_][a-zA-Z0-9_-]*)\s*,\s*([0-9]*\.?[0-9]+)\s*\)")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_-]*)\s*\}\}")
_CSS_COLOR4_RE = re.compile(r"\brgba?\(\s*\d+\s+\d+\s+\d+\s*/")

SELECTOR_MACROS: dict[str, tuple[str, ...]] = {
    "bms-overview": (
        ".blurred-overview.overview-components-light",
        ".blurred-overview.overview-components-dark",
        ".blurred-overview.overview-components-transparent",
    ),
    "bms-folder-dialog": (
        ".blurred-overview .app-folder-dialog.appfolder-dialogs-light",
        ".blurred-overview .app-folder-dialog.appfolder-dialogs-dark",
        ".blurred-overview .app-folder-dialog.appfolder-dialogs-transparent",
    ),
    "bms-popup-light": (
        ".bms-popup-background-light",
        ".bms-popup-surface-light",
    ),
    "bms-popup-dark": (
        ".bms-popup-background-dark",
        ".bms-popup-surface-dark",
    ),
    "panel-overview": (
        "#panelBox #panel:overview",
        "#panelBox.bms-panel-overview-light-theme #panel:overview",
    ),
    "dock-light": (
        "#dashtodockContainer #dash.light-dash",
        "#overviewGroup #dash.light-dash",
    ),
    "dock-dark": (
        "#dashtodockContainer #dash.dark-dash",
        "#overviewGroup #dash.dark-dash",
    ),
}


def _parse_rgb(name: str, raw: object) -> tuple[int, int, int]:
    if isinstance(raw, str):
        match = _HEX_RE.match(raw.strip())
        if match:
            hex_text = match.group(1)
            return int(hex_text[0:2], 16), int(hex_text[2:4], 16), int(hex_text[4:6], 16)
    if (
        isinstance(raw, list)
        and len(raw) == 3
        and all(isinstance(channel, int) and 0 <= channel <= 255 for channel in raw)
    ):
        return raw[0], raw[1], raw[2]
    raise RuntimeError(f"Primitive '{name}' is not a valid #RRGGBB color or [r, g, b] list: {raw!r}")


def _format_primitive(raw: object) -> str:
    if isinstance(raw, list) and len(raw) == 3:
        r, g, b = raw
        return f"rgb({r}, {g}, {b})"
    if isinstance(raw, (str, int, float)):
        return str(raw)
    raise RuntimeError(f"Unsupported primitive token value: {raw!r}")


def resolve_tokens(palette: dict) -> dict[str, str]:
    """Resolve Layer 1 (primitives) and Layer 2 (semantics) into flat CSS values."""
    raw_primitives = palette.get("primitives", {})
    raw_semantics = palette.get("semantics", {})
    if not isinstance(raw_primitives, dict) or not isinstance(raw_semantics, dict):
        raise RuntimeError("Palette 'primitives' and 'semantics' must be JSON objects.")

    tokens: dict[str, str] = {}
    rgb_primitives: dict[str, tuple[int, int, int]] = {}

    for name, value in raw_primitives.items():
        tokens[name] = _format_primitive(value)
        if isinstance(value, list) or (isinstance(value, str) and _HEX_RE.match(value.strip())):
            rgb_primitives[name] = _parse_rgb(name, value)

    def _replace_rgba(match: re.Match[str]) -> str:
        color_name, alpha_text = match.group(1), match.group(2)
        if color_name not in rgb_primitives:
            raise RuntimeError(f"Unknown color primitive '{color_name}' in rgba({color_name}, {alpha_text})")
        r, g, b = rgb_primitives[color_name]
        return f"rgba({r}, {g}, {b}, {alpha_text})"

    # Resolve semantics in declaration order so later semantic tokens can reference earlier ones.
    for name, raw_val in raw_semantics.items():
        if not isinstance(raw_val, str):
            raise RuntimeError(f"Semantic token '{name}' must be a string, got {type(raw_val).__name__}")
        text = raw_val.strip()
        if text in tokens:
            resolved = tokens[text]
        else:
            resolved = _RGBA_CALL_RE.sub(_replace_rgba, text)
            resolved = _PLACEHOLDER_RE.sub(
                lambda m: _lookup_token(tokens, m.group(1), context=f"semantic '{name}'"),
                resolved,
            )
        tokens[name] = resolved

    return tokens


def _lookup_token(tokens: dict[str, str], name: str, context: str) -> str:
    if name not in tokens:
        raise RuntimeError(f"Undefined design token '{name}' referenced in {context}")
    return tokens[name]


def _combine_prefix(prefix: str, selector: str) -> str:
    sel = selector.strip()
    if not sel or sel == "&":
        return prefix
    if sel.startswith("&"):
        return f"{prefix}{sel[1:]}"
    return f"{prefix} {sel}"


def _expand_inner_rules(prefixes: tuple[str, ...], body: str) -> str:
    """Prefix every rule selector inside an @expand block with each macro prefix."""
    out: list[str] = []
    pos = 0
    length = len(body)

    while pos < length:
        # Preserve leading whitespace and comments between rules.
        ws_match = re.match(r"(?:\s+|/\*[\s\S]*?\*/)+", body[pos:])
        if ws_match:
            chunk = ws_match.group(0)
            # Strip indentation spaces left at the end of a blank line before the next selector.
            out.append(re.sub(r"\n[ \t]+$", "\n", chunk))
            pos += len(chunk)
            if pos >= length:
                break

        brace_open = body.find("{", pos)
        if brace_open == -1:
            trailing = body[pos:].strip()
            if trailing:
                raise RuntimeError(f"Malformed CSS inside @expand block near: {trailing[:60]!r}")
            break

        raw_selector = body[pos:brace_open].strip()
        # Find matching closing brace.
        depth = 1
        scan = brace_open + 1
        while scan < length and depth > 0:
            if body[scan] == "{":
                depth += 1
            elif body[scan] == "}":
                depth -= 1
            scan += 1
        if depth != 0:
            raise RuntimeError(f"Unclosed '{{' inside @expand block for selector: {raw_selector!r}")

        decl_block = body[brace_open:scan]
        selectors = [part.strip() for part in raw_selector.split(",") if part.strip()]
        expanded_selectors = [
            _combine_prefix(prefix, sel) for prefix in prefixes for sel in selectors
        ]
        # Dedent inner declarations by two spaces for clean output formatting.
        lines = decl_block.splitlines()
        cleaned_lines = [lines[0]] + [
            line[2:] if line.startswith("  ") else line for line in lines[1:]
        ]
        out.append(",\n".join(expanded_selectors) + " " + "\n".join(cleaned_lines))
        pos = scan

    return "".join(out).strip()


def expand_macros(template_text: str) -> str:
    """Expand @expand <macro> { ... } blocks into standard flat GNOME Shell CSS."""
    out: list[str] = []
    pos = 0
    length = len(template_text)
    directive_re = re.compile(r"@expand\s+([a-zA-Z0-9_-]+)\s*\{")

    while pos < length:
        match = directive_re.search(template_text, pos)
        if not match:
            out.append(template_text[pos:])
            break

        out.append(template_text[pos:match.start()])
        macro_name = match.group(1)
        if macro_name not in SELECTOR_MACROS:
            known = ", ".join(sorted(SELECTOR_MACROS))
            raise RuntimeError(f"Unknown @expand macro '{macro_name}'. Available: {known}")

        depth = 1
        scan = match.end()
        while scan < length and depth > 0:
            if template_text[scan] == "{":
                depth += 1
            elif template_text[scan] == "}":
                depth -= 1
            scan += 1
        if depth != 0:
            raise RuntimeError(f"Unclosed @expand '{macro_name}' block")

        inner = template_text[match.end():scan - 1]
        out.append(_expand_inner_rules(SELECTOR_MACROS[macro_name], inner))
        pos = scan

    return "".join(out)


def validate_st_css(css: str) -> None:
    """Verify rendered CSS is compatible with GNOME Shell's St/Cogl parser."""
    if "{{" in css or "}}" in css:
        raise RuntimeError("Rendered CSS still contains unresolved template placeholders.")
    if "@expand" in css:
        raise RuntimeError("Rendered CSS still contains unexpanded @expand directives.")
    if "var(--" in css:
        raise RuntimeError("Rendered CSS contains CSS Custom Properties (var(--...)), unsupported by GNOME Shell St.")
    if _CSS_COLOR4_RE.search(css):
        raise RuntimeError("Rendered CSS contains CSS Color 4 slash syntax, unsupported by GNOME Shell St.")

    depth = 0
    in_comment = False
    i = 0
    n = len(css)
    while i < n:
        if not in_comment and css[i:i + 2] == "/*":
            in_comment = True
            i += 2
            continue
        if in_comment:
            if css[i:i + 2] == "*/":
                in_comment = False
                i += 2
            else:
                i += 1
            continue
        if css[i] == "{":
            depth += 1
        elif css[i] == "}":
            depth -= 1
            if depth < 0:
                raise RuntimeError("Rendered CSS has unmatched closing brace '}'.")
        i += 1
    if in_comment:
        raise RuntimeError("Rendered CSS has an unclosed block comment.")
    if depth != 0:
        raise RuntimeError("Rendered CSS has unbalanced braces.")


def render_shell_theme(template_name: str, palette_path: Path, mode_name: str) -> str:
    """Render a modular shell CSS template directory using a mode's two-layer palette.json."""
    template_dir = paths.THEMES_DIR / template_name
    if not template_dir.is_dir():
        raise RuntimeError(f"Missing shell theme template directory: {template_dir}")
    if not palette_path.is_file():
        raise RuntimeError(f"Missing palette file for mode '{mode_name}': {palette_path}")

    palette = json.loads(palette_path.read_text(encoding="utf-8"))
    tokens = resolve_tokens(palette)

    template_files = sorted(template_dir.glob("*.css.tmpl"))
    if not template_files:
        raise RuntimeError(f"No .css.tmpl files found in template directory: {template_dir}")

    title = palette.get("name", mode_name)
    sections = [
        "/*\n"
        f" * Managed by eton-desktop (mode: {mode_name}, theme: {title})\n"
        f" * Template: {template_name} | Palette: {palette_path.name}\n"
        " * Do not edit the installed stylesheet by hand.\n"
        " */"
    ]

    for tmpl_path in template_files:
        raw = tmpl_path.read_text(encoding="utf-8")
        expanded = expand_macros(raw)
        rendered = _PLACEHOLDER_RE.sub(
            lambda m: _lookup_token(tokens, m.group(1), context=tmpl_path.name),
            expanded,
        )
        sections.append(rendered.strip())

    css = "\n\n".join(sections) + "\n"
    validate_st_css(css)
    return css
