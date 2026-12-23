"""Fetch and cache Path of Exile 2 economy prices from poe.ninja."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .parser import ParsedItem, normalize_name


USER_AGENT = (
    "Poe2PriceOverlay/1.0 (desktop overlay; economy lookup; +https://poe.ninja/docs/api)"
)
BASE_URL = "https://poe.ninja"
CACHE_TTL_SECONDS = 30 * 60
REQUEST_TIMEOUT = 25

EXCHANGE_TYPES = [
    "Currency",
    "Fragments",
    "Abyss",
    "UncutGems",
    "LineageSupportGems",
    "Essences",
    "SoulCores",
    "Idols",
    "Runes",
    "Ritual",
    "Expedition",
    "Delirium",
    "Breach",
    "Verisium",
    "Forgemarks",
]

STASH_TYPES = [
    "UniqueWeapons",
    "UniqueArmours",
    "UniqueAccessories",
    "UniqueFlasks",
    "UniqueCharms",
    "UniqueJewels",
    "UniqueSanctumRelics",
    "UniqueTablets",
    "PrecursorTablets",
]


class NinjaUnreachable(Exception):
    """poe.ninja could not be reached and no usable cache exists."""


@dataclass
class PriceQuote:
    name: str
    base_type: str
    category: str
    variant: str | None
    corrupted: bool | None
    primary_value: float
    primary_currency: str
    exalted_value: float | None
    chaos_value: float | None
    listing_count: int | None
    league: str
    source: str
    cached: bool
    stale: bool
    fetched_at: float
    alternatives: list["PriceQuote"] = field(default_factory=list)

    def format_primary(self) -> str:
        return f"{_fmt(self.primary_value)} {self.primary_currency}"


@dataclass
class LookupResult:
    status: str
    message: str
    item_name: str
    quote: PriceQuote | None = None
    league: str = ""
    stack_size: int | None = None


def default_cache_dir() -> Path:
    override = os.environ.get("POE2_OVERLAY_CACHE")
    if override:
        return Path(override)
    return Path.home() / ".poe2-overlay" / "cache"


def _fmt(value: float) -> str:
    if value >= 100:
        return f"{value:,.0f}"
    if value >= 10:
        return f"{value:,.1f}"
    if value >= 1:
        return f"{value:,.2f}"
    if value >= 0.01:
        return f"{value:.3f}"
    return f"{value:.4g}"


class PriceClient:
    def __init__(
        self,
        cache_dir: Path | None = None,
        base_url: str = BASE_URL,
        ttl_seconds: int = CACHE_TTL_SECONDS,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else default_cache_dir()
        self.base_url = base_url.rstrip("/")
        self.ttl_seconds = ttl_seconds
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._index: dict[str, list[dict[str, Any]]] = {}
        self._rates: dict[str, float] = {}
        self._primary = "divine"
        self._league = ""
        self._loaded_at = 0.0
        self._from_cache = False
        self._stale = False
        self._currency_icons: dict[str, str] = {}

    def list_leagues(self) -> list[dict[str, str]]:
        payload, _meta = self._get_json("/poe2/api/economy/leagues", cache_key="leagues")
        if not isinstance(payload, list):
            raise NinjaUnreachable("poe.ninja returned an unexpected league list.")
        return [{"id": row["id"], "name": row.get("name") or row["id"]} for row in payload]

    def default_league(self) -> str:
        leagues = self.list_leagues()
        if not leagues:
            raise NinjaUnreachable("poe.ninja returned no Path of Exile 2 leagues.")
        return leagues[0]["id"]

    def ensure_loaded(self, league: str, force: bool = False) -> None:
        if (
            not force
            and self._league == league
            and self._index
            and (time.time() - self._loaded_at) < self.ttl_seconds
        ):
            return
        self._load_league(league, force=force)

    def lookup(self, item: ParsedItem, league: str | None = None) -> LookupResult:
        try:
            league = league or self._league or self.default_league()
            self.ensure_loaded(league)
        except NinjaUnreachable as exc:
            return LookupResult(
                status="unreachable",
                message=str(exc),
                item_name=item.display_name,
                league=league or "",
            )

        matches = self._match(item)
        if not matches:
            return LookupResult(
                status="no_price",
                message=(
                    f"No poe.ninja price for {item.display_name}. "
                    "Rare and magic gear is not in the poe.ninja overview."
                ),
                item_name=item.display_name,
                league=league,
            )

        quotes = [self._to_quote(row, league) for row in matches]
        best = quotes[0]
        best.alternatives = quotes[1:]
        note = "Cached price" if best.cached else "Live poe.ninja price"
        if best.stale:
            note = "Stale cached price; poe.ninja was unreachable"
        if item.stack_size and item.stack_size > 1:
            note += f" · stack of {item.stack_size}"
        return LookupResult(
            status="priced",
            message=note,
            item_name=item.display_name,
            quote=best,
            league=league,
            stack_size=item.stack_size,
        )

    def lookup_name(self, name: str, league: str | None = None) -> LookupResult:
        item = ParsedItem(raw=name, name=name, base_type=name)
        return self.lookup(item, league=league)

    def catalog(self) -> list[dict[str, Any]]:
        """Unique priced rows currently loaded for the active league."""
        rows: list[dict[str, Any]] = []
        seen: set[tuple[Any, ...]] = set()
        for group in self._index.values():
            for row in group:
                marker = (
                    row.get("name"),
                    row.get("baseType"),
                    row.get("variant"),
                    row.get("corrupted"),
                    row.get("category"),
                )
                if marker in seen:
                    continue
                seen.add(marker)
                rows.append(row)
        return rows

    def lookup_row(self, row: dict[str, Any], league: str | None = None) -> LookupResult:
        item = ParsedItem(
            raw=str(row.get("name") or ""),
            name=str(row.get("name") or ""),
            base_type=str(row.get("baseType") or row.get("name") or ""),
            rarity=str(row.get("variant") or ""),
            corrupted=bool(row.get("corrupted")),
        )
        return self.lookup(item, league=league)

    def _load_league(self, league: str, force: bool = False) -> None:
        index: dict[str, list[dict[str, Any]]] = {}
        rates: dict[str, float] = {}
        icons: dict[str, str] = {}
        primary = "divine"
        any_network = False
        any_cache = False
        stale = False
        errors: list[str] = []

        for kind in EXCHANGE_TYPES:
            path = (
                "/poe2/api/economy/exchange/current/overview?"
                + urllib.parse.urlencode({"league": league, "type": kind})
            )
            try:
                payload, meta = self._get_json(
                    path, cache_key=f"{league}__exchange__{kind}", force=force
                )
            except NinjaUnreachable as exc:
                errors.append(f"{kind}: {exc}")
                continue
            any_network = any_network or meta["network"]
            any_cache = any_cache or meta["cached"]
            stale = stale or meta["stale"]
            core = payload.get("core") or {}
            if core.get("rates"):
                rates.update({k: float(v) for k, v in core["rates"].items() if v})
            if core.get("primary"):
                primary = str(core["primary"])
            self._remember_icons(icons, core.get("items") or [])
            self._remember_icons(icons, payload.get("items") or [])
            items = {row.get("id"): row for row in (payload.get("items") or [])}
            for line in payload.get("lines") or []:
                meta_item = items.get(line.get("id")) or {}
                name = meta_item.get("name")
                if not name or line.get("primaryValue") is None:
                    continue
                self._add(
                    index,
                    {
                        "name": name,
                        "baseType": name,
                        "category": kind,
                        "variant": None,
                        "corrupted": None,
                        "primaryValue": float(line["primaryValue"]),
                        "listingCount": None,
                        "kind": "exchange",
                    },
                )

        for kind in STASH_TYPES:
            path = (
                "/poe2/api/economy/stash/current/item/overview?"
                + urllib.parse.urlencode({"league": league, "type": kind})
            )
            try:
                payload, meta = self._get_json(
                    path, cache_key=f"{league}__stash__{kind}", force=force
                )
            except NinjaUnreachable as exc:
                errors.append(f"{kind}: {exc}")
                continue
            any_network = any_network or meta["network"]
            any_cache = any_cache or meta["cached"]
            stale = stale or meta["stale"]
            core = payload.get("core") or {}
            if core.get("rates"):
                rates.update({k: float(v) for k, v in core["rates"].items() if v})
            if core.get("primary"):
                primary = str(core["primary"])
            self._remember_icons(icons, core.get("items") or [])
            for line in payload.get("lines") or []:
                name = line.get("name")
                if not name or line.get("primaryValue") is None:
                    continue
                self._add(
                    index,
                    {
                        "name": name,
                        "baseType": line.get("baseType") or name,
                        "category": kind,
                        "variant": line.get("variant"),
                        "corrupted": line.get("corrupted"),
                        "primaryValue": float(line["primaryValue"]),
                        "listingCount": line.get("listingCount"),
                        "kind": "stash",
                    },
                )

        if not index:
            raise NinjaUnreachable(
                "poe.ninja is unreachable and no cached prices are available."
            )

        self._index = index
        self._rates = rates
        self._currency_icons = icons
        self._primary = primary
        self._league = league
        self._loaded_at = time.time()
        self._from_cache = any_cache and not any_network
        self._stale = stale

    def currency_icon_url(self, currency_name: str) -> str | None:
        return self._currency_icons.get(normalize_name(currency_name))

    def currency_divine_value(self, currency_name: str) -> float | None:
        """Divine Orb value of one Exalted Orb or Chaos Orb from the loaded league."""
        rows = self._index.get(normalize_name(currency_name)) or []
        if rows and rows[0].get("primaryValue") is not None:
            return float(rows[0]["primaryValue"])
        key = {
            "exalted orb": "exalted",
            "chaos orb": "chaos",
        }.get(normalize_name(currency_name))
        rate = self._rates.get(key) if key else None
        if rate:
            return 1.0 / float(rate)
        return None

    def _remember_icons(self, icons: dict[str, str], rows: list[Any]) -> None:
        for row in rows:
            if not isinstance(row, dict):
                continue
            name = row.get("name")
            image = row.get("image")
            if name and image:
                icons[normalize_name(str(name))] = str(image)

    def _add(self, index: dict[str, list[dict[str, Any]]], row: dict[str, Any]) -> None:
        index.setdefault(normalize_name(row["name"]), []).append(row)

    def _match(self, item: ParsedItem) -> list[dict[str, Any]]:
        keys = []
        if item.name:
            keys.append(normalize_name(item.name))
        if item.base_type and normalize_name(item.base_type) not in keys:
            keys.append(normalize_name(item.base_type))

        rows: list[dict[str, Any]] = []
        for key in keys:
            rows.extend(self._index.get(key) or [])
        if not rows:
            return []

        # Prefer an exact unique/base pair when the clipboard has both names.
        if item.name and item.base_type and item.name != item.base_type:
            paired = [
                row
                for row in rows
                if normalize_name(row["name"]) == normalize_name(item.name)
                and normalize_name(row["baseType"]) == normalize_name(item.base_type)
            ]
            if paired:
                rows = paired

        rarity = (item.rarity or "").strip().lower()
        if rarity in {"normal", "magic", "rare"}:
            variant_rows = [
                row
                for row in rows
                if (row.get("variant") or "").strip().lower() == rarity
            ]
            if variant_rows:
                rows = variant_rows

        if item.corrupted:
            corrupted_rows = [row for row in rows if row.get("corrupted") is True]
            if corrupted_rows:
                rows = corrupted_rows
        else:
            clean_rows = [row for row in rows if row.get("corrupted") is not True]
            if clean_rows:
                rows = clean_rows

        # Highest confidence first: exact name, then cheaper ambiguity last.
        rows = sorted(
            rows,
            key=lambda row: (
                0 if normalize_name(row["name"]) == normalize_name(item.name) else 1,
                -(row.get("listingCount") or 0),
            ),
        )
        # Deduplicate identical quotes.
        seen: set[tuple[Any, ...]] = set()
        unique_rows: list[dict[str, Any]] = []
        for row in rows:
            marker = (
                row["name"],
                row["baseType"],
                row.get("variant"),
                row.get("corrupted"),
                row["category"],
            )
            if marker in seen:
                continue
            seen.add(marker)
            unique_rows.append(row)
        return unique_rows

    def _to_quote(self, row: dict[str, Any], league: str) -> PriceQuote:
        primary_value = float(row["primaryValue"])
        exalted_rate = self._rates.get("exalted")
        chaos_rate = self._rates.get("chaos")
        return PriceQuote(
            name=row["name"],
            base_type=row["baseType"],
            category=row["category"],
            variant=row.get("variant"),
            corrupted=row.get("corrupted"),
            primary_value=primary_value,
            primary_currency=_currency_label(self._primary),
            exalted_value=(primary_value * exalted_rate) if exalted_rate else None,
            chaos_value=(primary_value * chaos_rate) if chaos_rate else None,
            listing_count=row.get("listingCount"),
            league=league,
            source="poe.ninja",
            cached=self._from_cache,
            stale=self._stale,
            fetched_at=self._loaded_at,
        )

    def _get_json(
        self, path: str, cache_key: str, force: bool = False
    ) -> tuple[Any, dict[str, bool]]:
        cache_path = self.cache_dir / f"{_safe_key(cache_key)}.json"
        cached = _read_cache(cache_path)
        now = time.time()
        if (
            cached
            and not force
            and (now - cached.get("fetched_at", 0)) < self.ttl_seconds
        ):
            return cached["payload"], {"network": False, "cached": True, "stale": False}

        url = self.base_url + path
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        if cached and cached.get("etag"):
            headers["If-None-Match"] = cached["etag"]

        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                raw = response.read()
                etag = response.headers.get("ETag")
                payload = json.loads(raw.decode("utf-8"))
                _write_cache(
                    cache_path,
                    {
                        "fetched_at": now,
                        "etag": etag,
                        "url": url,
                        "payload": payload,
                    },
                )
                return payload, {"network": True, "cached": False, "stale": False}
        except urllib.error.HTTPError as exc:
            if exc.code == 304 and cached:
                cached["fetched_at"] = now
                _write_cache(cache_path, cached)
                return cached["payload"], {"network": True, "cached": True, "stale": False}
            if cached:
                return cached["payload"], {"network": False, "cached": True, "stale": True}
            raise NinjaUnreachable(f"HTTP {exc.code} from poe.ninja") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            if cached:
                return cached["payload"], {"network": False, "cached": True, "stale": True}
            raise NinjaUnreachable(f"poe.ninja is unreachable ({exc}).") from exc


def _currency_label(primary: str) -> str:
    labels = {
        "divine": "Divine Orb",
        "exalted": "Exalted Orb",
        "chaos": "Chaos Orb",
    }
    return labels.get(primary, primary)


def _safe_key(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-._" else "_" for ch in value)


def _read_cache(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _write_cache(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    tmp.replace(path)
