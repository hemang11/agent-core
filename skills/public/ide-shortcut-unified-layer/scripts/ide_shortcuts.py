#!/usr/bin/env python3
"""
ide_shortcuts.py

Export / import keyboard shortcuts between IDEs via a canonical JSON.
Supports: intellij, cursor, vscode.

Canonical schema:
{
  "version": 1,
  "source_ide": "intellij" | "cursor" | "vscode",
  "exported_at": "<ISO-8601 UTC>",
  "shortcuts": [
    {
      "intent":     "edit.copy" | null,
      "ide_action": "$Copy" | "editor.action.clipboardCopyAction" | ...,
      "keys":       ["meta c", "shift meta f"],
      "when":       null | "editorTextFocus",
      "raw":        { ... original source fragment ... }
    }
  ]
}
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import platform
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
SUPPORTED_IDES = ("intellij", "cursor", "vscode")

# ---------- mapping table ----------

SCRIPT_DIR = Path(__file__).resolve().parent


def _load_mappings() -> dict[str, dict[str, str]]:
    data = json.loads((SCRIPT_DIR / "mappings.json").read_text())
    return {k: v for k, v in data.items() if not k.startswith("_")}


def _native_to_intent(mappings: dict[str, dict[str, str]], ide: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for intent, per_ide in mappings.items():
        native = per_ide.get(ide)
        if native:
            out[native] = intent
    return out


# ---------- key normalization ----------

_IJ_MODS = ("shift", "ctrl", "control", "alt", "meta")
_VSCODE_MOD_ALIASES = {
    "cmd": "meta",
    "command": "meta",
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "option": "alt",
    "shift": "shift",
}
_VSCODE_FROM_CANONICAL = {
    "meta": "cmd",
    "ctrl": "ctrl",
    "alt": "alt",
    "shift": "shift",
}


def _canon_chord(raw: str, ide: str) -> str:
    """Normalize a single chord (one key combo) to lowercase space-separated modifiers + key."""
    raw = raw.strip().lower()
    if not raw:
        return raw
    sep = "+" if "+" in raw else " "
    parts = [p.strip() for p in raw.split(sep) if p.strip()]
    mods: list[str] = []
    key: str | None = None
    for p in parts:
        alias = _VSCODE_MOD_ALIASES.get(p, p)
        if alias in ("shift", "ctrl", "alt", "meta"):
            if alias not in mods:
                mods.append(alias)
        else:
            key = p
    order = {"shift": 0, "ctrl": 1, "alt": 2, "meta": 3}
    mods.sort(key=lambda m: order.get(m, 9))
    if key is None:
        return " ".join(mods)
    return " ".join(mods + [key]) if mods else key


def _canon_keys(raw: str, ide: str) -> list[str]:
    """A binding may contain multiple chords (IntelliJ 'second-keystroke', VS Code '<chord> <chord>')."""
    if not raw:
        return []
    # VS Code uses space between chords; IntelliJ uses a separate second-keystroke attr (handled by caller).
    chords = raw.strip().split()
    # Re-join: IntelliJ chords are already space-separated mods+key in XML attrs,
    # so _canon_chord is fed per-attribute by the caller. For VS Code combine below.
    return [c for c in (_canon_chord(chords_join, ide) for chords_join in [" ".join(chords)]) if c]


def _canon_vscode_keys(raw: str) -> list[str]:
    if not raw:
        return []
    # VS Code: "cmd+k cmd+s" -> two chords
    chords = re.split(r"\s+", raw.strip())
    return [_canon_chord(c, "vscode") for c in chords if c]


def _to_vscode_key(canonical: str) -> str:
    parts = canonical.split()
    out: list[str] = []
    for p in parts:
        out.append(_VSCODE_FROM_CANONICAL.get(p, p))
    # VS Code uses "+" joiner within a chord
    return "+".join(out) if out else ""


def _to_intellij_keystroke(canonical_chord: str) -> str:
    # IntelliJ expects "shift ctrl alt meta KEY" - space separated, mods lowercase, KEY may be upper
    parts = canonical_chord.split()
    mods = [p for p in parts if p in ("shift", "ctrl", "alt", "meta")]
    keys = [p for p in parts if p not in ("shift", "ctrl", "alt", "meta")]
    order = {"shift": 0, "ctrl": 1, "alt": 2, "meta": 3}
    mods.sort(key=lambda m: order.get(m, 9))
    if not keys:
        return " ".join(mods)
    key = keys[0]
    # IntelliJ uses single capital letter for most letters
    if len(key) == 1 and key.isalpha():
        key = key.upper()
    return " ".join(mods + [key])


# ---------- default paths ----------


def _mac_home() -> Path:
    return Path.home()


def default_path(ide: str, for_write: bool = False) -> Path:
    home = _mac_home()
    system = platform.system()
    if ide == "cursor":
        if system == "Darwin":
            return home / "Library/Application Support/Cursor/User/keybindings.json"
        if system == "Linux":
            return home / ".config/Cursor/User/keybindings.json"
        if system == "Windows":
            return Path(os.environ.get("APPDATA", "")) / "Cursor/User/keybindings.json"
    if ide == "vscode":
        if system == "Darwin":
            return home / "Library/Application Support/Code/User/keybindings.json"
        if system == "Linux":
            return home / ".config/Code/User/keybindings.json"
        if system == "Windows":
            return Path(os.environ.get("APPDATA", "")) / "Code/User/keybindings.json"
    if ide == "intellij":
        # Let caller pick the keymap file via _pick_intellij_keymap when reading.
        # For writes we default to a fresh "imported.xml" under the most recent product keymaps dir.
        base = home / "Library/Application Support/JetBrains"
        if not base.exists() and system == "Linux":
            base = home / ".config/JetBrains"
        return base
    raise ValueError(f"Unsupported ide: {ide}")


def _pick_intellij_keymap(base: Path) -> Path:
    """Find the most recently modified keymap XML under JetBrains/<Product>/keymaps/."""
    if not base.exists():
        raise FileNotFoundError(f"JetBrains config dir not found: {base}")
    candidates: list[Path] = []
    for product_dir in base.iterdir():
        km_dir = product_dir / "keymaps"
        if km_dir.is_dir():
            candidates.extend(km_dir.glob("*.xml"))
    if not candidates:
        raise FileNotFoundError(
            f"No IntelliJ keymap XML found under {base}/<Product>/keymaps/. "
            f"Pass --path explicitly."
        )
    return max(candidates, key=lambda p: p.stat().st_mtime)


# ---------- EXPORT ----------


def export_intellij(source: Path) -> list[dict[str, Any]]:
    tree = ET.parse(source)
    root = tree.getroot()
    shortcuts: list[dict[str, Any]] = []
    for action in root.findall("action"):
        action_id = action.get("id") or ""
        for ks in action.findall("keyboard-shortcut"):
            first = ks.get("first-keystroke") or ""
            second = ks.get("second-keystroke") or ""
            keys: list[str] = []
            if first:
                keys.append(_canon_chord(first, "intellij"))
            if second:
                keys.append(_canon_chord(second, "intellij"))
            shortcuts.append({
                "ide_action": action_id,
                "keys": keys,
                "when": None,
                "raw": {
                    "first-keystroke": first,
                    "second-keystroke": second or None,
                },
            })
    return shortcuts


def export_vscode_like(source: Path) -> list[dict[str, Any]]:
    text = source.read_text() if source.exists() else "[]"
    data = _strip_jsonc(text)
    try:
        entries = json.loads(data) if data.strip() else []
    except json.JSONDecodeError as e:
        raise SystemExit(f"Could not parse {source}: {e}")
    shortcuts: list[dict[str, Any]] = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        key = e.get("key") or ""
        shortcuts.append({
            "ide_action": e.get("command", ""),
            "keys": _canon_vscode_keys(key),
            "when": e.get("when"),
            "raw": e,
        })
    return shortcuts


def do_export(args: argparse.Namespace) -> int:
    mappings = _load_mappings()
    ide = args.ide
    src_default = default_path(ide)
    if ide == "intellij":
        source = Path(args.path) if args.path else _pick_intellij_keymap(src_default)
    else:
        source = Path(args.path) if args.path else src_default
    if not source.exists():
        print(f"ERROR: source not found: {source}", file=sys.stderr)
        return 2

    if ide == "intellij":
        shortcuts = export_intellij(source)
    else:
        shortcuts = export_vscode_like(source)

    native_to_intent = _native_to_intent(mappings, ide)
    for s in shortcuts:
        s["intent"] = native_to_intent.get(s.get("ide_action"))

    payload = {
        "version": SCHEMA_VERSION,
        "source_ide": ide,
        "exported_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "shortcuts": shortcuts,
    }
    out = Path(args.output or "shortcuts.json")
    out.write_text(json.dumps(payload, indent=2))
    mapped = sum(1 for s in shortcuts if s["intent"])
    print(f"Exported {len(shortcuts)} shortcuts from {ide} ({mapped} mapped to canonical intents)")
    print(f"  source: {source}")
    print(f"  output: {out}")
    return 0


# ---------- IMPORT ----------


def _translate(
    entry: dict[str, Any],
    source_ide: str,
    target_ide: str,
    mappings: dict[str, dict[str, str]],
) -> str | None:
    """Return the target-IDE native command for this entry, or None if unmapped."""
    intent = entry.get("intent")
    if intent and intent in mappings:
        native = mappings[intent].get(target_ide)
        if native:
            return native
    if source_ide == target_ide:
        return entry.get("ide_action") or None
    return None


def import_to_vscode_like(
    canonical: dict[str, Any],
    target_ide: str,
    target_path: Path,
    mappings: dict[str, dict[str, str]],
    merge: bool,
) -> tuple[int, list[dict[str, Any]]]:
    source_ide = canonical.get("source_ide", "")
    new_entries: list[dict[str, Any]] = []
    unmapped: list[dict[str, Any]] = []
    for s in canonical.get("shortcuts", []):
        native = _translate(s, source_ide, target_ide, mappings)
        if not native:
            unmapped.append(s)
            continue
        keys = s.get("keys") or []
        if not keys:
            unmapped.append(s)
            continue
        vs_key = " ".join(_to_vscode_key(k) for k in keys if k)
        entry: dict[str, Any] = {"key": vs_key, "command": native}
        if s.get("when"):
            entry["when"] = s["when"]
        new_entries.append(entry)

    target_path.parent.mkdir(parents=True, exist_ok=True)
    if merge and target_path.exists():
        existing_text = target_path.read_text()
        try:
            existing = json.loads(_strip_jsonc(existing_text) or "[]")
        except json.JSONDecodeError:
            existing = []
        existing = [e for e in existing if not (
            isinstance(e, dict)
            and any(e.get("command") == n.get("command") and e.get("key") == n.get("key") for n in new_entries)
        )]
        combined = existing + new_entries
    else:
        combined = new_entries

    target_path.write_text(json.dumps(combined, indent=2))
    return len(new_entries), unmapped


def import_to_intellij(
    canonical: dict[str, Any],
    target_path: Path,
    mappings: dict[str, dict[str, str]],
    merge: bool,
) -> tuple[int, list[dict[str, Any]]]:
    source_ide = canonical.get("source_ide", "")
    unmapped: list[dict[str, Any]] = []

    if merge and target_path.exists():
        try:
            tree = ET.parse(target_path)
            root = tree.getroot()
        except ET.ParseError:
            root = ET.Element("keymap", {"version": "1", "name": "imported", "parent": "macOS"})
            tree = ET.ElementTree(root)
    else:
        root = ET.Element("keymap", {"version": "1", "name": "imported", "parent": "macOS"})
        tree = ET.ElementTree(root)

    existing: dict[str, ET.Element] = {a.get("id", ""): a for a in root.findall("action")}
    count = 0

    for s in canonical.get("shortcuts", []):
        native = _translate(s, source_ide, "intellij", mappings)
        if not native:
            unmapped.append(s)
            continue
        keys = s.get("keys") or []
        if not keys:
            unmapped.append(s)
            continue
        action_el = existing.get(native)
        if action_el is None:
            action_el = ET.SubElement(root, "action", {"id": native})
            existing[native] = action_el
        else:
            for ks in list(action_el.findall("keyboard-shortcut")):
                action_el.remove(ks)
        attrs: dict[str, str] = {"first-keystroke": _to_intellij_keystroke(keys[0])}
        if len(keys) > 1:
            attrs["second-keystroke"] = _to_intellij_keystroke(keys[1])
        ET.SubElement(action_el, "keyboard-shortcut", attrs)
        count += 1

    target_path.parent.mkdir(parents=True, exist_ok=True)
    ET.indent(tree, space="  ")
    tree.write(target_path, encoding="utf-8", xml_declaration=True)
    return count, unmapped


def do_import(args: argparse.Namespace) -> int:
    mappings = _load_mappings()
    ide = args.ide
    in_path = Path(args.input or "shortcuts.json")
    if not in_path.exists():
        print(f"ERROR: input not found: {in_path}", file=sys.stderr)
        return 2
    canonical = json.loads(in_path.read_text())

    if ide == "intellij":
        if args.path:
            target = Path(args.path)
        else:
            base = default_path("intellij")
            # Write into the first JetBrains product dir we can find, as imported.xml
            if not base.exists():
                print(
                    f"ERROR: JetBrains config dir not found at {base}. "
                    f"Pass --path with a keymap XML path.",
                    file=sys.stderr,
                )
                return 2
            products = [p for p in base.iterdir() if (p / "keymaps").is_dir()]
            if not products:
                print(
                    f"ERROR: No JetBrains product with keymaps/ dir under {base}. "
                    f"Pass --path.",
                    file=sys.stderr,
                )
                return 2
            products.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            target = products[0] / "keymaps" / "imported.xml"
    else:
        target = Path(args.path) if args.path else default_path(ide, for_write=True)

    if args.replace and target.exists() and not args.yes:
        print(f"About to REPLACE {target}. Re-run with --yes to confirm.", file=sys.stderr)
        return 3

    if ide == "intellij":
        applied, unmapped = import_to_intellij(
            canonical, target, mappings, merge=not args.replace
        )
    else:
        applied, unmapped = import_to_vscode_like(
            canonical, ide, target, mappings, merge=not args.replace
        )

    report = Path(args.report or "shortcuts.unmapped.json")
    if unmapped:
        report.write_text(json.dumps({
            "source_ide": canonical.get("source_ide"),
            "target_ide": ide,
            "unmapped": unmapped,
        }, indent=2))

    print(f"Imported into {ide}: {applied} applied, {len(unmapped)} unmapped")
    print(f"  target: {target}")
    if unmapped:
        print(f"  unmapped report: {report}")
    print("Reload the IDE to pick up the new bindings.")
    return 0


# ---------- misc ----------


def _strip_jsonc(text: str) -> str:
    """Strip // line comments and /* block */ comments from JSONC (VS Code config)."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    str_ch = ""
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == str_ch:
                in_str = False
            i += 1
            continue
        if c in ('"', "'"):
            in_str = True
            str_ch = c
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Export/import IDE keyboard shortcuts via a canonical JSON.")
    sub = p.add_subparsers(dest="cmd", required=True)

    ep = sub.add_parser("export", help="Export shortcuts from an IDE to canonical JSON")
    ep.add_argument("--ide", required=True, choices=SUPPORTED_IDES)
    ep.add_argument("--path", help="Override source file path (IDE-specific).")
    ep.add_argument("--output", help="Output JSON path (default: ./shortcuts.json)")
    ep.set_defaults(func=do_export)

    ip = sub.add_parser("import", help="Import canonical JSON into an IDE")
    ip.add_argument("--ide", required=True, choices=SUPPORTED_IDES)
    ip.add_argument("--input", help="Input JSON path (default: ./shortcuts.json)")
    ip.add_argument("--path", help="Override target file path (IDE-specific).")
    ip.add_argument("--report", help="Where to write unmapped entries (default: ./shortcuts.unmapped.json)")
    mode = ip.add_mutually_exclusive_group()
    mode.add_argument("--merge", action="store_true", default=True, help="Merge into existing (default)")
    mode.add_argument("--replace", action="store_true", help="Replace the destination file")
    ip.add_argument("--yes", action="store_true", help="Confirm destructive --replace")
    ip.set_defaults(func=do_import)

    lp = sub.add_parser("list-ides", help="List supported IDEs")
    lp.set_defaults(func=lambda a: (print("\n".join(SUPPORTED_IDES)), 0)[1])

    return p


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
