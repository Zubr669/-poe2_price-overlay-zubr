"""Read the system clipboard without talking to the game process."""

from __future__ import annotations

import shutil
import subprocess
import sys


def read_clipboard() -> str:
    if sys.platform == "win32":
        return _read_windows_clipboard()
    return _read_unix_clipboard()


def write_clipboard(text: str) -> None:
    if sys.platform == "win32":
        _write_windows_clipboard(text)
        return
    _write_unix_clipboard(text)


def _read_unix_clipboard() -> str:
    commands: list[list[str]] = []
    if shutil.which("xclip"):
        commands.append(["xclip", "-selection", "clipboard", "-o"])
    if shutil.which("xsel"):
        commands.append(["xsel", "--clipboard", "--output"])
    if shutil.which("wl-paste"):
        commands.append(["wl-paste", "--no-newline"])
    if shutil.which("pbpaste"):
        commands.append(["pbpaste"])

    last_error = "No clipboard tool found (install xclip on Linux)."
    for command in commands:
        try:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                timeout=2,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            last_error = str(exc)
            continue
        if completed.returncode == 0:
            return completed.stdout.decode("utf-8", errors="replace")
        last_error = completed.stderr.decode("utf-8", errors="replace") or last_error
    raise RuntimeError(last_error)


def _write_unix_clipboard(text: str) -> None:
    if shutil.which("xclip"):
        subprocess.run(
            ["xclip", "-selection", "clipboard"],
            input=text.encode("utf-8"),
            check=True,
            timeout=2,
        )
        return
    if shutil.which("pbcopy"):
        subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True, timeout=2)
        return
    raise RuntimeError("No clipboard writer found (install xclip on Linux).")


def _read_windows_clipboard() -> str:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL

    cf_unicode = 13
    if not user32.OpenClipboard(None):
        raise RuntimeError("Could not open the Windows clipboard.")
    try:
        if not user32.IsClipboardFormatAvailable(cf_unicode):
            return ""
        handle = user32.GetClipboardData(cf_unicode)
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return ""
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def _write_windows_clipboard(text: str) -> None:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    gmem_moveable = 0x0002
    cf_unicode = 13
    data = text.encode("utf-16-le") + b"\x00\x00"

    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.restype = wintypes.BOOL

    handle = kernel32.GlobalAlloc(gmem_moveable, len(data))
    if not handle:
        raise RuntimeError("Could not allocate clipboard memory.")
    pointer = kernel32.GlobalLock(handle)
    ctypes.memmove(pointer, data, len(data))
    kernel32.GlobalUnlock(handle)

    if not user32.OpenClipboard(None):
        raise RuntimeError("Could not open the Windows clipboard.")
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(cf_unicode, handle):
            raise RuntimeError("Could not write the Windows clipboard.")
    finally:
        user32.CloseClipboard()
