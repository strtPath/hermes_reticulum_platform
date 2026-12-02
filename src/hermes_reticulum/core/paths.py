"""Resolve one Hermes home's Reticulum storage path (Card A31, D5).

This is the single implementation of A17's storage-path order:

1. ``platforms.reticulum.storage_path`` in ``<home>/config.yaml``
2. ``RETICULUM_STORAGE_PATH`` in ``<home>/.env``
3. ``RETICULUM_STORAGE`` in ``<home>/.env`` (the legacy spelling)
4. ``<home>/.reticulum-gateway/storage``

The module is stdlib-only on purpose: ``install.sh`` runs it with the system
interpreter before any venv exists,

    PYTHONPATH=<checkout>/src python3 -m hermes_reticulum.core.paths --home <home>

and prints what it returns into that home's ``.env``. A17 imports
``resolve_storage_path`` from here; nothing else in the package imports the
gateway. A tiny YAML subset reader is included because PyYAML is not a
dependency of this package; it understands the mapping/sequence shapes a
Hermes ``config.yaml`` uses for these keys, and leaves anything else alone.
"""

from __future__ import annotations

import os
import sys

DEFAULT_STORAGE_DIRNAME = ".reticulum-gateway"
DEFAULT_STORAGE_LEAF = "storage"

CONFIG_PATH_KEY = "platforms.reticulum.storage_path"
ENV_PATH_KEY = "RETICULUM_STORAGE_PATH"
LEGACY_ENV_PATH_KEY = "RETICULUM_STORAGE"


# ─── Minimal YAML subset reader ──────────────────────────────────────────────
# Only what the installer needs: nested mappings, block sequences, flow
# sequences of scalars, quoted scalars, comments. Unknown constructs stay as
# strings rather than raising: a resolver must never make an install fail
# because a config carries a key it does not understand.


def _strip_comment(raw: str) -> str:
    out: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(raw):
        ch = raw[i]
        if quote is not None:
            out.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(raw):
                out.append(raw[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
        elif ch == "#" and (i == 0 or raw[i - 1].isspace()):
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out).rstrip()


def _split_flow(text: str) -> list[str]:
    items: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    depth = 0
    for ch in text:
        if quote is not None:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch in "[{":
            depth += 1
            buf.append(ch)
        elif ch in "]}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            items.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if buf:
        items.append("".join(buf).strip())
    return [item for item in items if item != ""]


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        inner = text[1:-1]
        if text[0] == "'":
            return inner.replace("''", "'")
        return (
            inner.replace("\\\\", "\\")
            .replace('\\"', '"')
            .replace("\\n", "\n")
            .replace("\\t", "\t")
        )
    return text


def _parse_scalar(text: str):
    text = text.strip()
    if not text:
        return None
    if text[0] == "[" and text[-1] == "]":
        return [_parse_scalar(item) for item in _split_flow(text[1:-1])]
    if text[0] == "{" and text[-1] == "}":
        mapping = {}
        for item in _split_flow(text[1:-1]):
            key, sep, value = item.partition(":")
            if sep:
                mapping[_unquote(key.strip())] = _parse_scalar(value)
        return mapping
    if text[0] in ("'", '"'):
        return _unquote(text)
    return text


def _split_key(text: str) -> tuple[str, str] | None:
    quote: str | None = None
    for i, ch in enumerate(text):
        if quote is not None:
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
        elif ch == ":":
            return _unquote(text[:i].strip()), text[i + 1 :].strip()
    return None


def _logical_lines(text: str):
    for raw in text.splitlines():
        line = _strip_comment(raw)
        if not line.strip() or line.strip() in ("---", "..."):
            continue
        indent = len(line) - len(line.lstrip(" "))
        yield indent, line.strip()


def _parse_list(lines, index: int, indent: int):
    values = []
    while index < len(lines) and lines[index][0] == indent:
        if not lines[index][1].startswith("-"):
            break
        values.append(_parse_scalar(lines[index][1][1:].strip()))
        index += 1
    return values, index


def _parse_map(lines, index: int, indent: int):
    mapping = {}
    while index < len(lines) and lines[index][0] == indent:
        if lines[index][1].startswith("-"):
            break
        split = _split_key(lines[index][1])
        if split is None:
            index += 1
            continue
        key, rest = split
        index += 1
        if rest:
            mapping[key] = _parse_scalar(rest)
            continue
        if index < len(lines) and lines[index][0] > indent:
            value, index = _parse_block(lines, index, lines[index][0])
            mapping[key] = value
        elif (
            index < len(lines)
            and lines[index][0] == indent
            and lines[index][1].startswith("-")
        ):
            # PyYAML's safe_dump puts a block sequence at the key's own
            # indentation; hand-written YAML usually indents it one level.
            value, index = _parse_list(lines, index, indent)
            mapping[key] = value
        else:
            mapping[key] = None
    return mapping, index


def _parse_block(lines, index: int, indent: int):
    if lines[index][1].startswith("-"):
        return _parse_list(lines, index, indent)
    return _parse_map(lines, index, indent)


def parse_yaml_subset(text: str):
    """Parse the mapping/sequence subset used by Hermes config files."""
    lines = list(_logical_lines(text))
    if not lines:
        return {}
    value, _ = _parse_block(lines, 0, lines[0][0])
    return value


def load_config(home: str | os.PathLike[str]) -> dict:
    """Return ``<home>/config.yaml`` as a dict; ``{}`` when absent/unreadable."""
    path = os.path.join(os.path.abspath(os.path.expanduser(str(home))), "config.yaml")
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return {}
    parsed = parse_yaml_subset(text)
    return parsed if isinstance(parsed, dict) else {}


def _dig(mapping, dotted: str):
    node = mapping
    for part in dotted.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(part)
    return node


# ─── .env reader ─────────────────────────────────────────────────────────────


def read_env_value(
    home: str | os.PathLike[str], key: str
) -> str | None:
    """Last assignment of ``key`` in ``<home>/.env``; empty counts as unset."""
    path = os.path.join(os.path.abspath(os.path.expanduser(str(home))), ".env")
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.readlines()
    except OSError:
        return None
    value: str | None = None
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        name, sep, rest = line.partition("=")
        if not sep or name.strip() != key:
            continue
        rest = rest.strip()
        if rest[:1] in ("'", '"'):
            quote = rest[0]
            end = rest.find(quote, 1)
            value = rest[1:end] if end != -1 else rest[1:]
        else:
            value = _strip_comment(rest).strip()
    return value or None


# ─── The resolver ────────────────────────────────────────────────────────────


def default_storage_path(home: str | os.PathLike[str]) -> str:
    """A home's own default path: ``<home>/.reticulum-gateway/storage``."""
    home = os.path.abspath(os.path.expanduser(str(home)))
    return os.path.join(home, DEFAULT_STORAGE_DIRNAME, DEFAULT_STORAGE_LEAF)


def resolve_storage_path(home: str | os.PathLike[str]) -> str:
    """Apply A17's order and return the resolved storage directory."""
    home = os.path.abspath(os.path.expanduser(str(home)))
    value = _dig(load_config(home), CONFIG_PATH_KEY)
    if not value:
        value = read_env_value(home, ENV_PATH_KEY)
    if not value:
        value = read_env_value(home, LEGACY_ENV_PATH_KEY)
    if not value:
        return default_storage_path(home)
    expanded = os.path.expanduser(os.path.expandvars(str(value)))
    return os.path.abspath(expanded)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    home = None
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in ("-h", "--help"):
            print(
                "usage: python3 -m hermes_reticulum.core.paths --home <home>",
                file=sys.stderr,
            )
            return 0
        if arg == "--home" and index + 1 < len(args):
            home = args[index + 1]
            index += 2
            continue
        if arg.startswith("--home="):
            home = arg.split("=", 1)[1]
            index += 1
            continue
        print(f"unknown argument: {arg}", file=sys.stderr)
        print(
            "usage: python3 -m hermes_reticulum.core.paths --home <home>",
            file=sys.stderr,
        )
        return 2
    if not home:
        print(
            "usage: python3 -m hermes_reticulum.core.paths --home <home>",
            file=sys.stderr,
        )
        return 2
    print(resolve_storage_path(home))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
