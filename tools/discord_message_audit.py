#!/usr/bin/env python3
"""Read-only inventory of Discord message builders and send/edit paths.

Run:
    python tools/discord_message_audit.py
    python tools/discord_message_audit.py --json

This deliberately reports call sites instead of rewriting them. Each reported
legacy path can then be migrated in a small, tested PR without changing bot
behaviour, permissions, component IDs or stored data.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import tokenize
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_PARTS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", "tests", "tools", ".claude",
    "dist", "build", ".mypy_cache", ".ruff_cache",
}
SOURCE_SUFFIXES = {".py"}
CALL_METHODS = {"send", "send_message", "edit"}
EMBED_BUILDERS = {
    "discord_embed": re.compile(r"\bdiscord\s*\.\s*Embed\s*\("),
    "brand_make_embed": re.compile(r"\b(?:_make_brand_embed|make_embed)\s*\("),
    "brand_build_spec": re.compile(r"\bbuild_embed_spec\s*\("),
    "modern_layout": re.compile(r"\b(?:layout_from_spec|layout_from_embed)\s*\("),
}
STYLE_HELPERS = {
    "styled_send": re.compile(r"\bsend_styled\s*\("),
    "styled_edit": re.compile(r"\bedit_styled\s*\("),
    "styled_upsert": re.compile(r"\bupsert_styled\s*\("),
}


def _has_embed_keyword(tokens: list[tokenize.TokenInfo]) -> bool:
    for index in range(len(tokens) - 1):
        if tokens[index].type == tokenize.NAME and tokens[index].string in {"embed", "embeds"}:
            if tokens[index + 1].type == tokenize.OP and tokens[index + 1].string == "=":
                return True
    return False


def _call_tokens(tokens: list[tokenize.TokenInfo], start: int) -> tuple[list[tokenize.TokenInfo], int]:
    """Return one balanced call's tokens and the index after its closing parenthesis."""
    opening = start + 1
    if opening >= len(tokens) or tokens[opening].type != tokenize.OP or tokens[opening].string != "(":
        return [], opening
    depth = 0
    selected: list[tokenize.TokenInfo] = []
    for index in range(opening, len(tokens)):
        item = tokens[index]
        selected.append(item)
        if item.type == tokenize.OP and item.string == "(":
            depth += 1
        elif item.type == tokenize.OP and item.string == ")":
            depth -= 1
            if depth == 0:
                return selected, index + 1
    return selected, len(tokens)


def audit_source(source: str) -> list[dict]:
    """Return a stable list of design-relevant call sites for one Python source."""
    hits: list[dict] = []
    lines = source.splitlines()

    for kind, pattern in EMBED_BUILDERS.items():
        for match in pattern.finditer(source):
            line = source.count("\n", 0, match.start()) + 1
            hits.append({"kind": kind, "line": line, "snippet": lines[line - 1].strip()[:180]})

    for kind, pattern in STYLE_HELPERS.items():
        for match in pattern.finditer(source):
            line = source.count("\n", 0, match.start()) + 1
            hits.append({"kind": kind, "line": line, "snippet": lines[line - 1].strip()[:180]})

    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        tokens = []

    for index, item in enumerate(tokens):
        if item.type != tokenize.NAME or item.string not in CALL_METHODS:
            continue
        if index == 0 or tokens[index - 1].type != tokenize.OP or tokens[index - 1].string != ".":
            continue
        call, _ = _call_tokens(tokens, index)
        if not call or not _has_embed_keyword(call):
            continue
        kind = "raw_edit_embed" if item.string == "edit" else "raw_send_embed"
        hits.append({
            "kind": kind,
            "line": item.start[0],
            "snippet": lines[item.start[0] - 1].strip()[:180],
        })

    # A constructor may occur as an argument to a builder; retain both call-site
    # types because one measures visual structure and the other measures delivery.
    return sorted(hits, key=lambda hit: (hit["line"], hit["kind"]))


def _source_files(root: Path):
    for path in sorted(root.rglob("*.py")):
        if any(part in EXCLUDED_PARTS for part in path.relative_to(root).parts):
            continue
        yield path


def build_inventory(root: Path = ROOT) -> dict:
    by_file: dict[str, dict] = {}
    totals: Counter = Counter()
    for path in _source_files(root):
        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        hits = audit_source(source)
        relative = path.relative_to(root).as_posix()
        if relative == "pulse_discord_style.py":
            hits = [hit for hit in hits if hit["kind"] not in {"raw_send_embed", "raw_edit_embed"}]
        if not hits:
            continue
        counts = dict(Counter(hit["kind"] for hit in hits))
        by_file[relative] = {"counts": counts, "hits": hits}
        totals.update(counts)
    return {
        "files_scanned": sum(1 for _ in _source_files(root)),
        "files_with_discord_design_calls": len(by_file),
        "totals": dict(sorted(totals.items())),
        "files": by_file,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args(argv)
    inventory = build_inventory()
    if args.json:
        print(json.dumps(inventory, ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    print("Pulse Discord Design Audit (read-only)")
    print(f"Python-Dateien gescannt: {inventory['files_scanned']}")
    print(f"Dateien mit Discord-Design-Aufrufen: {inventory['files_with_discord_design_calls']}")
    print("\nAufrufe nach Typ:")
    for kind, count in inventory["totals"].items():
        print(f"  {kind:20} {count:5}")
    print("\nDateien mit Fundstellen:")
    for path, data in inventory["files"].items():
        summary = ", ".join(f"{key}={value}" for key, value in data["counts"].items())
        print(f"  {path}: {summary}")
    print("\nHinweis: Der Audit verändert keine Dateien und ersetzt keine manuelle Prüfung.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
