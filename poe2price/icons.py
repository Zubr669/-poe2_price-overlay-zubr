"""Download and cache currency icons from poe.ninja."""

from __future__ import annotations

import hashlib
import urllib.error
import urllib.request
from pathlib import Path

from .ninja import USER_AGENT, default_cache_dir


def icon_cache_dir(cache_dir: Path | None = None) -> Path:
    root = Path(cache_dir) if cache_dir else default_cache_dir()
    path = root / "icons"
    path.mkdir(parents=True, exist_ok=True)
    return path


def fetch_icon_bytes(url: str, cache_dir: Path | None = None) -> bytes | None:
    """Return icon bytes, or None when the image cannot be fetched."""
    if not url:
        return None
    folder = icon_cache_dir(cache_dir)
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
    suffix = ".webp" if url.lower().endswith(".webp") else ".img"
    cached = folder / f"{digest}{suffix}"
    if cached.exists() and cached.stat().st_size > 0:
        return cached.read_bytes()

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "image/webp,image/*,*/*"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            data = response.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    if not data:
        return None
    cached.write_bytes(data)
    return data
