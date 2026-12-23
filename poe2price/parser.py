"""Parse Path of Exile 2 item text copied with Ctrl+C."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


SEPARATOR = "--------"
STACK_RE = re.compile(r"^Stack Size:\s*([\d,]+)\s*/\s*([\d,]+)", re.IGNORECASE)
ITEM_CLASS_RE = re.compile(r"^Item Class:\s*(.+)$", re.IGNORECASE)
RARITY_RE = re.compile(r"^Rarity:\s*(.+)$", re.IGNORECASE)

# Clipboard rarities that poe.ninja prices as catalogued items.
PRICED_RARITIES = {
    "normal",
    "magic",
    "unique",
    "currency",
    "gem",
    "rare",  # precursor tablets are priced by rarity
}


@dataclass
class ParsedItem:
    raw: str
    item_class: str = ""
    rarity: str = ""
    name: str = ""
    base_type: str = ""
    stack_size: int | None = None
    stack_max: int | None = None
    corrupted: bool = False
    lines: list[str] = field(default_factory=list)

    @property
    def display_name(self) -> str:
        if self.name and self.base_type and self.name != self.base_type:
            return f"{self.name} ({self.base_type})"
        return self.name or self.base_type or "Unknown item"

    @property
    def looks_like_item(self) -> bool:
        return bool(self.item_class or self.rarity or self.name)


def _clean_lines(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    # Drop a UTF-8 BOM if the clipboard included one.
    if text.startswith("\ufeff"):
        text = text[1:]
    return [line.rstrip() for line in text.split("\n")]


def parse_item_text(text: str) -> ParsedItem | None:
    """Return a parsed item, or None when the text is not PoE item copy."""
    if not text or not text.strip():
        return None

    lines = _clean_lines(text)
    if not lines:
        return None

    item = ParsedItem(raw=text, lines=lines)
    body_start = 0

    class_match = ITEM_CLASS_RE.match(lines[0])
    if class_match:
        item.item_class = class_match.group(1).strip()
        body_start = 1
    elif not any(ITEM_CLASS_RE.match(line) or RARITY_RE.match(line) for line in lines[:4]):
        return None

    if body_start < len(lines):
        rarity_match = RARITY_RE.match(lines[body_start])
        if rarity_match:
            item.rarity = rarity_match.group(1).strip()
            body_start += 1

    name_lines: list[str] = []
    for line in lines[body_start:]:
        if line.strip() == SEPARATOR:
            break
        if line.strip():
            name_lines.append(line.strip())

    rarity_key = item.rarity.lower()
    if rarity_key in {"rare", "unique"} and len(name_lines) >= 2:
        item.name = name_lines[0]
        item.base_type = name_lines[1]
    elif name_lines:
        item.name = name_lines[0]
        item.base_type = name_lines[1] if len(name_lines) > 1 else name_lines[0]
    else:
        return None

    for line in lines:
        stack_match = STACK_RE.match(line.strip())
        if stack_match:
            item.stack_size = int(stack_match.group(1).replace(",", ""))
            item.stack_max = int(stack_match.group(2).replace(",", ""))
            break

    item.corrupted = any(line.strip().lower() == "corrupted" for line in lines)
    return item


def normalize_name(value: str) -> str:
    value = value.replace("’", "'").replace("`", "'")
    value = re.sub(r"\s+", " ", value).strip().lower()
    return value
