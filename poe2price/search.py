"""Forgiving item-name search with optional regular expressions."""

from __future__ import annotations

import re
from typing import Any

from .parser import normalize_name

HINT_LIMIT = 8
MAX_PATTERN = 80
REGEX_MARKERS = set(".^$*+?{}[]\\|()")


def looks_like_regex(query: str) -> bool:
    text = query.strip()
    if len(text) >= 2 and text.startswith("/") and text.endswith("/"):
        return True
    return any(char in REGEX_MARKERS for char in text)


def regex_source(query: str) -> str:
    text = query.strip()
    if len(text) >= 2 and text.startswith("/") and text.endswith("/"):
        return text[1:-1]
    return text


def suggest(query: str, rows: list[dict[str, Any]], limit: int = HINT_LIMIT) -> tuple[list[dict[str, Any]], str]:
    """Return ranked catalog rows and a short note about how the query was read."""
    text = query.strip()
    if not text:
        return [], ""

    if looks_like_regex(text):
        pattern = regex_source(text)
        if not pattern or len(pattern) > MAX_PATTERN:
            return [], "Regex is empty or too long"
        try:
            compiled = re.compile(pattern, re.IGNORECASE)
        except re.error:
            matches = _plain_matches(text, rows)
            return matches[:limit], "Regex is not valid, matching the text instead"
        matched = [row for row in rows if _regex_hits(compiled, row)]
        matched.sort(key=lambda row: _rank(text, row))
        return matched[:limit], "Regex match"

    matched = _plain_matches(text, rows)
    return matched[:limit], "Name match"


def hint_label(row: dict[str, Any]) -> str:
    name = str(row.get("name") or "")
    base = str(row.get("baseType") or "")
    variant = row.get("variant")
    parts = [name]
    if base and normalize_name(base) != normalize_name(name):
        parts.append(base)
    if variant:
        parts.append(str(variant))
    return " · ".join(parts)


def _plain_matches(query: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    needle = normalize_name(query)
    tokens = [token for token in needle.split(" ") if token]
    compact = needle.replace(" ", "")
    matched = []
    for row in rows:
        hay = _haystack(row)
        hay_compact = hay.replace(" ", "")
        if needle in hay or (compact and compact in hay_compact):
            matched.append(row)
            continue
        if tokens and all(token in hay for token in tokens):
            matched.append(row)
    matched.sort(key=lambda row: _rank(query, row))
    return matched


def _regex_hits(compiled: re.Pattern[str], row: dict[str, Any]) -> bool:
    fields = (
        str(row.get("name") or ""),
        str(row.get("baseType") or ""),
        hint_label(row),
    )
    return any(compiled.search(field) for field in fields)


def _haystack(row: dict[str, Any]) -> str:
    parts = [str(row.get("name") or ""), str(row.get("baseType") or ""), str(row.get("variant") or "")]
    return normalize_name(" ".join(parts))


def _rank(query: str, row: dict[str, Any]) -> tuple[int, str]:
    name = normalize_name(str(row.get("name") or ""))
    needle = normalize_name(regex_source(query) if looks_like_regex(query) else query)
    if name == needle:
        rank = 0
    elif name.startswith(needle):
        rank = 1
    elif needle in name:
        rank = 2
    else:
        rank = 3
    return rank, name
