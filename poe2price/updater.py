"""Install the newest stable GitHub release of the overlay."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

REPO = "Zubr669/-poe2_price-overlay-zubr"
RELEASES_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=100"
USER_AGENT = "Poe2PriceOverlay/1.0 (desktop overlay; release update)"
REQUEST_TIMEOUT = 25

FetchJson = Callable[[str], Any]
FetchBytes = Callable[[str], bytes]


@dataclass
class UpdateResult:
    status: str
    message: str
    tag: str = ""
    installed: bool = False


def install_dir() -> Path:
    return Path(__file__).resolve().parent.parent


def installed_version(root: Path | None = None) -> str:
    root = root or install_dir()
    version_file = root / "VERSION"
    if version_file.is_file():
        text = version_file.read_text(encoding="utf-8").strip()
        if text:
            return normalize_version(text)
    from . import __version__

    return normalize_version(__version__)


def normalize_version(value: str) -> str:
    text = value.strip()
    if text.lower().startswith("v") and len(text) > 1 and text[1].isdigit():
        return text[1:]
    return text


def latest_stable_release(releases: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the newest release that is not a draft and not a prerelease."""
    for release in releases:
        if not isinstance(release, dict):
            continue
        if release.get("draft") or release.get("prerelease"):
            continue
        if release.get("tag_name"):
            return release
    return None


def check_and_install(
    root: Path | None = None,
    fetch_json: FetchJson | None = None,
    fetch_bytes: FetchBytes | None = None,
) -> UpdateResult:
    root = root or install_dir()
    fetch_json = fetch_json or _get_json
    fetch_bytes = fetch_bytes or _get_bytes
    try:
        payload = fetch_json(RELEASES_URL)
    except Exception as exc:  # noqa: BLE001 — report the failure and keep files
        return UpdateResult(
            status="unreachable",
            message=f"GitHub is unreachable ({exc}). Installed files were left unchanged.",
        )

    if not isinstance(payload, list):
        return UpdateResult(
            status="unreachable",
            message="GitHub is unreachable (unexpected release list). Installed files were left unchanged.",
        )

    release = latest_stable_release(payload)
    if release is None:
        return UpdateResult(
            status="no_stable_release",
            message="No stable GitHub release exists. Installed files were left unchanged.",
        )

    tag = str(release["tag_name"])
    current = installed_version(root)
    if normalize_version(tag) == current:
        return UpdateResult(
            status="up_to_date",
            message=f"Already up to date ({tag}).",
            tag=tag,
        )

    try:
        _install_release(release, root, fetch_bytes)
    except Exception as exc:  # noqa: BLE001
        return UpdateResult(
            status="install_failed",
            message=f"Could not install {tag} ({exc}). Installed files were left unchanged.",
            tag=tag,
        )

    return UpdateResult(
        status="installed",
        message=f"Installed stable release {tag}. Restarting the overlay.",
        tag=tag,
        installed=True,
    )


def restart_overlay(root: Path | None = None) -> None:
    root = root or install_dir()
    script = root / ("overlay.pyw" if sys.platform == "win32" and (root / "overlay.pyw").is_file() else "overlay.py")
    os.execv(sys.executable, [sys.executable, str(script)])


def _install_release(release: dict[str, Any], root: Path, fetch_bytes: FetchBytes) -> None:
    url = _download_url(release)
    if not url:
        raise RuntimeError("the release has no downloadable archive")
    archive = fetch_bytes(url)
    with tempfile.TemporaryDirectory(prefix="poe2-overlay-update-") as tmp:
        tmp_path = Path(tmp)
        zip_path = tmp_path / "release.zip"
        zip_path.write_bytes(archive)
        extract_dir = tmp_path / "extracted"
        extract_dir.mkdir()
        _safe_extract(zip_path, extract_dir)
        source = _overlay_root(extract_dir)
        if source is None:
            raise RuntimeError("the release archive does not contain the overlay")
        _replace_tree(source, root)
        (root / "VERSION").write_text(normalize_version(str(release["tag_name"])) + "\n", encoding="utf-8")


def _download_url(release: dict[str, Any]) -> str:
    for asset in release.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").lower()
        url = asset.get("browser_download_url")
        if url and name.endswith(".zip"):
            return str(url)
    return str(release.get("zipball_url") or "")


def _safe_extract(zip_path: Path, dest: Path) -> None:
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            target = (dest / info.filename).resolve()
            if dest.resolve() not in target.parents and target != dest.resolve():
                raise RuntimeError("the release archive contains an unsafe path")
        archive.extractall(dest)


def _overlay_root(extract_dir: Path) -> Path | None:
    if (extract_dir / "overlay.py").is_file():
        return extract_dir
    children = [path for path in extract_dir.iterdir() if path.is_dir()]
    for child in children:
        if (child / "overlay.py").is_file():
            return child
        nested = [path for path in child.iterdir() if path.is_dir()]
        for folder in nested:
            if (folder / "overlay.py").is_file():
                return folder
    return None


def _replace_tree(source: Path, dest: Path) -> None:
    for path in source.rglob("*"):
        if path.is_dir():
            continue
        relative = path.relative_to(source)
        if any(part == "__pycache__" for part in relative.parts):
            continue
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def _get_json(url: str) -> Any:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} from GitHub") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise RuntimeError(str(exc)) from exc


def _get_bytes(url: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/octet-stream"},
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} from GitHub") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(str(exc)) from exc
