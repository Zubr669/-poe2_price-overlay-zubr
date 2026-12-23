"""Hover-mode shortcut, Path of Exile 2 focus check, and Ctrl+C scan."""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from typing import Callable

DEFAULT_SHORTCUT = "F10"
SETTINGS_NAME = "settings.json"

# Path of Exile 2 defaults that a bare shortcut must not reuse.
POE2_RESERVED = {
    "F1",
    "F8",
    "F9",
    "TAB",
    "SPACE",
    "ENTER",
    "ESCAPE",
    "SHIFT",
    "CTRL",
    "ALT",
}


def settings_path() -> Path:
    return Path.home() / ".poe2-overlay" / SETTINGS_NAME


def load_shortcut() -> str:
    path = settings_path()
    if not path.is_file():
        return DEFAULT_SHORTCUT
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_SHORTCUT
    shortcut = normalize_shortcut(str(payload.get("hover_shortcut") or ""))
    return shortcut or DEFAULT_SHORTCUT


CLOSE_HIDE = "hide"
CLOSE_QUIT = "quit"
CLOSE_PROMPT = "prompt"
CLOSE_ACTIONS = {CLOSE_HIDE, CLOSE_QUIT, CLOSE_PROMPT}


def _read_settings() -> dict:
    path = settings_path()
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _write_settings(payload: dict) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def load_close_action() -> str:
    action = str(_read_settings().get("close_action") or CLOSE_HIDE)
    return action if action in CLOSE_ACTIONS else CLOSE_HIDE


def save_close_action(action: str) -> str:
    action = action if action in CLOSE_ACTIONS else CLOSE_HIDE
    payload = _read_settings()
    payload["close_action"] = action
    _write_settings(payload)
    return action


def save_shortcut(shortcut: str) -> str:
    shortcut = normalize_shortcut(shortcut) or DEFAULT_SHORTCUT
    payload = _read_settings()
    payload["hover_shortcut"] = shortcut
    _write_settings(payload)
    return shortcut


DEFAULT_WINDOW_WIDTH = 440
DEFAULT_WINDOW_HEIGHT = 600
MIN_WINDOW_WIDTH = 360
MIN_WINDOW_HEIGHT = 360


def load_window_geometry() -> tuple[int, int, int, int]:
    """Return saved width, height, x, and y, or the smaller default window."""
    payload = _read_settings()
    width = _positive_int(payload.get("window_width"), DEFAULT_WINDOW_WIDTH)
    height = _positive_int(payload.get("window_height"), DEFAULT_WINDOW_HEIGHT)
    x = _int_or(payload.get("window_x"), 40)
    y = _int_or(payload.get("window_y"), 40)
    width = max(MIN_WINDOW_WIDTH, width)
    height = max(MIN_WINDOW_HEIGHT, height)
    return width, height, x, y


def save_window_geometry(width: int, height: int, x: int, y: int) -> None:
    if width < MIN_WINDOW_WIDTH or height < MIN_WINDOW_HEIGHT:
        return
    payload = _read_settings()
    payload["window_width"] = int(width)
    payload["window_height"] = int(height)
    payload["window_x"] = int(x)
    payload["window_y"] = int(y)
    _write_settings(payload)


DEFAULT_OPACITY = 1.0
MIN_OPACITY = 0.3


def load_opacity() -> float:
    """Return the saved window opacity, fully opaque when nothing is saved."""
    raw = _read_settings().get("opacity", DEFAULT_OPACITY)
    try:
        opacity = float(raw)
    except (TypeError, ValueError):
        return DEFAULT_OPACITY
    if opacity > 1.0:
        opacity = opacity / 100.0
    return min(1.0, max(MIN_OPACITY, opacity))


def save_opacity(opacity: float) -> float:
    try:
        value = float(opacity)
    except (TypeError, ValueError):
        value = DEFAULT_OPACITY
    if value > 1.0:
        value = value / 100.0
    value = min(1.0, max(MIN_OPACITY, value))
    payload = _read_settings()
    payload["opacity"] = round(value, 2)
    _write_settings(payload)
    return value


def load_just_meter() -> bool:
    """Return whether the overlay should show only the price meter."""
    return bool(_read_settings().get("just_meter", False))


def save_just_meter(enabled: bool) -> bool:
    payload = _read_settings()
    payload["just_meter"] = bool(enabled)
    _write_settings(payload)
    return bool(enabled)


def _positive_int(value: object, default: int) -> int:
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def _int_or(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def normalize_shortcut(value: str) -> str:
    parts = [part.strip() for part in value.replace("-", "+").split("+") if part.strip()]
    if not parts:
        return ""
    names = []
    for part in parts:
        key = part.upper()
        aliases = {
            "CONTROL": "CTRL",
            "CONTROL_L": "CTRL",
            "CONTROL_R": "CTRL",
            "CTRL_L": "CTRL",
            "CTRL_R": "CTRL",
            "ALT_L": "ALT",
            "ALT_R": "ALT",
            "SHIFT_L": "SHIFT",
            "SHIFT_R": "SHIFT",
            "RETURN": "ENTER",
        }
        names.append(aliases.get(key, key))
    mods = [name for name in names if name in {"CTRL", "ALT", "SHIFT"}]
    keys = [name for name in names if name not in {"CTRL", "ALT", "SHIFT"}]
    if len(keys) != 1:
        return ""
    ordered = [name for name in ("CTRL", "ALT", "SHIFT") if name in mods]
    ordered.append(keys[0])
    return "+".join(ordered)


def shortcut_is_safe(shortcut: str) -> bool:
    normalized = normalize_shortcut(shortcut)
    if not normalized:
        return False
    if "+" not in normalized and normalized in POE2_RESERVED:
        return False
    return True


def shortcut_from_event(keysym: str, state: int) -> str:
    if keysym in {
        "Control_L",
        "Control_R",
        "Alt_L",
        "Alt_R",
        "Shift_L",
        "Shift_R",
        "Caps_Lock",
        "Num_Lock",
    }:
        return ""
    parts = []
    if state & 0x4:
        parts.append("CTRL")
    if state & 0x8 or state & 0x80:
        parts.append("ALT")
    if state & 0x1:
        parts.append("SHIFT")
    parts.append(keysym)
    return normalize_shortcut("+".join(parts))


def is_poe2_title(title: str) -> bool:
    return "path of exile 2" in title.lower()


def focused_window_title() -> str:
    if sys.platform == "win32":
        return _windows_focused_title()
    return _linux_focused_title()


def poe2_is_focused() -> bool:
    try:
        return is_poe2_title(focused_window_title())
    except Exception:
        return False


def send_copy() -> None:
    """Send the same Ctrl+C the player uses to copy the hovered item."""
    if sys.platform == "win32":
        _windows_send_copy()
        return
    _linux_send_copy()


class HoverHotkey:
    """Global shortcut that toggles hover mode, including while the game is focused."""

    def __init__(self, on_toggle: Callable[[], None]) -> None:
        self.on_toggle = on_toggle
        self.shortcut = DEFAULT_SHORTCUT
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._restart = threading.Event()

    def start(self, shortcut: str) -> None:
        self.shortcut = normalize_shortcut(shortcut) or DEFAULT_SHORTCUT
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def set_shortcut(self, shortcut: str) -> None:
        self.shortcut = normalize_shortcut(shortcut) or DEFAULT_SHORTCUT
        self._restart.set()

    def stop(self) -> None:
        self._stop.set()
        self._restart.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            self._restart.clear()
            try:
                if sys.platform == "win32":
                    self._windows_loop()
                else:
                    self._linux_loop()
            except Exception:
                time.sleep(0.5)

    def _windows_loop(self) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        mods, vk = _windows_hotkey(self.shortcut)
        if not user32.RegisterHotKey(None, 1, mods | 0x4000, vk):
            raise OSError("Could not register the hover shortcut.")
        msg = wintypes.MSG()
        try:
            while not self._stop.is_set() and not self._restart.is_set():
                ready = user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1)
                if ready:
                    if msg.message == 0x0312:  # WM_HOTKEY
                        self.on_toggle()
                    else:
                        user32.TranslateMessage(ctypes.byref(msg))
                        user32.DispatchMessageW(ctypes.byref(msg))
                else:
                    time.sleep(0.03)
        finally:
            user32.UnregisterHotKey(None, 1)

    def _linux_loop(self) -> None:
        import ctypes
        import ctypes.util

        x11 = ctypes.cdll.LoadLibrary(ctypes.util.find_library("X11") or "libX11.so.6")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        display = x11.XOpenDisplay(None)
        if not display:
            raise OSError("Could not open the X display.")
        x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x11.XDefaultRootWindow.restype = ctypes.c_ulong
        root = x11.XDefaultRootWindow(display)
        keycode, modifiers = _linux_hotkey(x11, display, self.shortcut)
        x11.XGrabKey.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
        ]
        # Grab with and without Caps Lock and Num Lock so the shortcut still fires.
        for extra in (0, 2, 16, 18):
            x11.XGrabKey(display, keycode, modifiers | extra, root, True, 1, 1)
        x11.XSelectInput.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_long]
        x11.XSelectInput(display, root, 1)  # KeyPressMask is not enough alone after a grab.
        x11.XPending.argtypes = [ctypes.c_void_p]
        x11.XPending.restype = ctypes.c_int
        x11.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        raw = ctypes.create_string_buffer(256)
        try:
            while not self._stop.is_set() and not self._restart.is_set():
                if x11.XPending(display):
                    x11.XNextEvent(display, raw)
                    event_type = ctypes.c_int.from_buffer(raw).value
                    if event_type == 2:  # KeyPress
                        self.on_toggle()
                else:
                    time.sleep(0.03)
        finally:
            x11.XUngrabKey.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                ctypes.c_uint,
                ctypes.c_ulong,
            ]
            for extra in (0, 2, 16, 18):
                x11.XUngrabKey(display, keycode, modifiers | extra, root)
            x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
            x11.XCloseDisplay(display)


def _windows_focused_title() -> str:
    import ctypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _linux_focused_title() -> str:
    import ctypes
    import ctypes.util

    x11 = ctypes.cdll.LoadLibrary(ctypes.util.find_library("X11") or "libX11.so.6")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    display = x11.XOpenDisplay(None)
    if not display:
        return ""
    try:
        x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x11.XDefaultRootWindow.restype = ctypes.c_ulong
        root = x11.XDefaultRootWindow(display)
        x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x11.XInternAtom.restype = ctypes.c_ulong
        active_atom = x11.XInternAtom(display, b"_NET_ACTIVE_WINDOW", 0)
        window = _read_window_property(x11, display, root, active_atom)
        if not window:
            return ""
        net_name = x11.XInternAtom(display, b"_NET_WM_NAME", 0)
        utf8 = x11.XInternAtom(display, b"UTF8_STRING", 0)
        title = _read_text_property(x11, display, window, net_name, utf8)
        if title:
            return title
        return _read_text_property(x11, display, window, 39, 31)  # XA_WM_NAME, XA_STRING
    finally:
        x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        x11.XCloseDisplay(display)


def _read_window_property(x11, display, window: int, atom: int) -> int:
    import ctypes

    actual_type = ctypes.c_ulong()
    actual_format = ctypes.c_int()
    nitems = ctypes.c_ulong()
    bytes_after = ctypes.c_ulong()
    prop = ctypes.c_void_p()
    x11.XGetWindowProperty.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_long,
        ctypes.c_long,
        ctypes.c_int,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    x11.XGetWindowProperty.restype = ctypes.c_int
    status = x11.XGetWindowProperty(
        display,
        window,
        atom,
        0,
        1,
        0,
        0,
        ctypes.byref(actual_type),
        ctypes.byref(actual_format),
        ctypes.byref(nitems),
        ctypes.byref(bytes_after),
        ctypes.byref(prop),
    )
    if status != 0 or not prop.value or nitems.value < 1:
        return 0
    value = ctypes.cast(prop, ctypes.POINTER(ctypes.c_ulong))[0]
    x11.XFree.argtypes = [ctypes.c_void_p]
    x11.XFree(prop)
    return int(value)


def _read_text_property(x11, display, window: int, atom: int, req_type: int) -> str:
    import ctypes

    actual_type = ctypes.c_ulong()
    actual_format = ctypes.c_int()
    nitems = ctypes.c_ulong()
    bytes_after = ctypes.c_ulong()
    prop = ctypes.c_void_p()
    x11.XGetWindowProperty.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_long,
        ctypes.c_long,
        ctypes.c_int,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    status = x11.XGetWindowProperty(
        display,
        window,
        atom,
        0,
        1024,
        0,
        req_type,
        ctypes.byref(actual_type),
        ctypes.byref(actual_format),
        ctypes.byref(nitems),
        ctypes.byref(bytes_after),
        ctypes.byref(prop),
    )
    if status != 0 or not prop.value or nitems.value < 1:
        return ""
    raw = ctypes.string_at(prop, nitems.value)
    x11.XFree.argtypes = [ctypes.c_void_p]
    x11.XFree(prop)
    return raw.decode("utf-8", errors="replace")


def _windows_send_copy() -> None:
    import ctypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    KEYEVENTF_KEYUP = 0x0002
    VK_CONTROL = 0x11
    VK_C = 0x43
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(VK_C, 0, 0, 0)
    user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def _linux_send_copy() -> None:
    import ctypes
    import ctypes.util

    x11 = ctypes.cdll.LoadLibrary(ctypes.util.find_library("X11") or "libX11.so.6")
    xtst = ctypes.cdll.LoadLibrary(ctypes.util.find_library("Xtst") or "libXtst.so.6")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    display = x11.XOpenDisplay(None)
    if not display:
        raise OSError("Could not open the X display.")
    try:
        x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
        x11.XStringToKeysym.restype = ctypes.c_ulong
        x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x11.XKeysymToKeycode.restype = ctypes.c_uint
        ctrl = x11.XKeysymToKeycode(display, x11.XStringToKeysym(b"Control_L"))
        key_c = x11.XKeysymToKeycode(display, x11.XStringToKeysym(b"c"))
        xtst.XTestFakeKeyEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.c_ulong,
        ]
        xtst.XTestFakeKeyEvent(display, ctrl, True, 0)
        xtst.XTestFakeKeyEvent(display, key_c, True, 0)
        xtst.XTestFakeKeyEvent(display, key_c, False, 0)
        xtst.XTestFakeKeyEvent(display, ctrl, False, 0)
        x11.XFlush.argtypes = [ctypes.c_void_p]
        x11.XFlush(display)
    finally:
        x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        x11.XCloseDisplay(display)


def _windows_hotkey(shortcut: str) -> tuple[int, int]:
    parts = normalize_shortcut(shortcut).split("+")
    mods = 0
    if "CTRL" in parts:
        mods |= 0x0002
    if "ALT" in parts:
        mods |= 0x0001
    if "SHIFT" in parts:
        mods |= 0x0004
    key = parts[-1]
    if key.startswith("F") and key[1:].isdigit():
        vk = 0x6F + int(key[1:])
    elif len(key) == 1:
        vk = ord(key)
    else:
        vk = 0x79  # F10
    return mods, vk


def _linux_hotkey(x11, display, shortcut: str) -> tuple[int, int]:
    import ctypes

    parts = normalize_shortcut(shortcut).split("+")
    modifiers = 0
    if "SHIFT" in parts:
        modifiers |= 1
    if "CTRL" in parts:
        modifiers |= 4
    if "ALT" in parts:
        modifiers |= 8
    key = parts[-1]
    name = key if not (len(key) == 1 and key.isalpha()) else key.lower()
    x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
    x11.XStringToKeysym.restype = ctypes.c_ulong
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XKeysymToKeycode.restype = ctypes.c_int
    keysym = x11.XStringToKeysym(name.encode("ascii"))
    keycode = x11.XKeysymToKeycode(display, keysym)
    if not keycode:
        raise OSError(f"Unknown shortcut key {key}")
    return keycode, modifiers
