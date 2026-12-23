"""System tray icon. Windows uses Shell_NotifyIcon from the standard library."""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from typing import Callable

ASSETS = Path(__file__).resolve().parent.parent / "assets"
TRAY_ICO = ASSETS / "tray-icon.ico"
TRAY_PNG = ASSETS / "tray-icon.png"


class TrayIcon:
    """Show, Update, and Quit from a tray menu. start() returns False on failure."""

    def __init__(
        self,
        root: tk.Tk,
        on_show: Callable[[], None],
        on_update: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self.root = root
        self.on_show = on_show
        self.on_update = on_update
        self.on_quit = on_quit
        self._impl: object | None = None

    def start(self) -> bool:
        try:
            if sys.platform == "win32":
                self._impl = _WindowsTray(self)
            else:
                self._impl = _linux_tray(self)
            self._impl.start()  # type: ignore[attr-defined]
            return True
        except Exception:
            self._impl = None
            return False

    def stop(self) -> None:
        if self._impl is not None:
            try:
                self._impl.stop()  # type: ignore[attr-defined]
            except Exception:
                pass
            self._impl = None

    def popup_menu(self, x: int, y: int) -> None:
        # A normal menu with the platform menu font, sized so Update, Show, and Quit stay readable.
        family = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
        menu = tk.Menu(
            self.root,
            tearoff=0,
            font=(family, 14),
            bg="#111111",
            fg="#ffffff",
            activebackground="#ffe08a",
            activeforeground="#111111",
            disabledforeground="#dddddd",
            bd=1,
            relief="solid",
            activeborderwidth=0,
        )
        menu.add_command(label="  Update  ", command=self.on_update)
        menu.add_command(label="  Show  ", command=self.on_show)
        menu.add_separator()
        menu.add_command(label="  Quit  ", command=self.on_quit)
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()
        self._menu = menu


class _WindowsTray:
    WM_TRAY = 0x0400 + 20
    WM_RBUTTONUP = 0x0205
    WM_LBUTTONUP = 0x0202
    WM_COMMAND = 0x0111
    NIM_ADD = 0
    NIM_DELETE = 2
    NIF_MESSAGE = 0x01
    NIF_ICON = 0x02
    NIF_TIP = 0x04
    ID_UPDATE = 1001
    ID_SHOW = 1002
    ID_QUIT = 1003

    def __init__(self, owner: TrayIcon) -> None:
        self.owner = owner
        self.hwnd = None
        self._wndproc = None
        self._nid = None
        self._hicon = None

    def start(self) -> None:
        import ctypes
        from ctypes import wintypes

        self.ctypes = ctypes
        self.wintypes = wintypes
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        wndproc_type = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        )
        self._wndproc = wndproc_type(self._handle)

        class WNDCLASS(ctypes.Structure):
            _fields_ = [
                ("style", wintypes.UINT),
                ("lpfnWndProc", wndproc_type),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
            ]

        class NOTIFYICONDATA(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("hWnd", wintypes.HWND),
                ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT),
                ("uCallbackMessage", wintypes.UINT),
                ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128),
                ("dwState", wintypes.DWORD),
                ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256),
                ("uVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD),
                ("guidItem", ctypes.c_byte * 16),
                ("hBalloonIcon", wintypes.HICON),
            ]

        self.NOTIFYICONDATA = NOTIFYICONDATA
        hinstance = self.kernel32.GetModuleHandleW(None)
        class_name = "Poe2PriceTray"
        wndclass = WNDCLASS()
        wndclass.lpfnWndProc = self._wndproc
        wndclass.hInstance = hinstance
        wndclass.lpszClassName = class_name
        atom = self.user32.RegisterClassW(ctypes.byref(wndclass))
        if not atom and ctypes.get_last_error() not in (0, 1410):
            raise OSError("Could not register the tray window class.")

        self.user32.CreateWindowExW.restype = wintypes.HWND
        self.hwnd = self.user32.CreateWindowExW(
            0,
            class_name,
            "PoE2 Prices",
            0,
            0,
            0,
            0,
            0,
            None,
            None,
            hinstance,
            None,
        )
        if not self.hwnd:
            raise OSError("Could not create the tray window.")

        icon = self._load_icon()
        nid = NOTIFYICONDATA()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATA)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = self.NIF_MESSAGE | self.NIF_ICON | self.NIF_TIP
        nid.uCallbackMessage = self.WM_TRAY
        nid.hIcon = icon
        nid.szTip = "PoE2 Prices"
        if not self.shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid)):
            raise OSError("Could not add the tray icon.")
        self._nid = nid
        self.owner.root.after(40, self._pump)

    def _load_icon(self):
        """Load the high-contrast mark. Fall back to the stock icon only if the file is missing."""
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        self.user32.LoadImageW.restype = self.wintypes.HANDLE
        self.user32.LoadImageW.argtypes = [
            self.wintypes.HINSTANCE,
            self.wintypes.LPCWSTR,
            self.wintypes.UINT,
            self.ctypes.c_int,
            self.ctypes.c_int,
            self.wintypes.UINT,
        ]
        if TRAY_ICO.is_file():
            handle = self.user32.LoadImageW(
                None, str(TRAY_ICO), IMAGE_ICON, 16, 16, LR_LOADFROMFILE
            )
            if handle:
                self._hicon = handle
                return handle
        return self.user32.LoadIconW(None, self.ctypes.c_wchar_p(32512))  # IDI_APPLICATION

    def _pump(self) -> None:
        if self.hwnd is None:
            return
        msg = self.wintypes.MSG()
        while self.user32.PeekMessageW(self.ctypes.byref(msg), self.hwnd, 0, 0, 1):
            self.user32.TranslateMessage(self.ctypes.byref(msg))
            self.user32.DispatchMessageW(self.ctypes.byref(msg))
        self.owner.root.after(40, self._pump)

    def _handle(self, hwnd, msg, wparam, lparam):
        if msg == self.WM_TRAY and lparam in (self.WM_RBUTTONUP, self.WM_LBUTTONUP):
            self.owner.root.after(0, self._show_menu)
            return 0
        if msg == self.WM_COMMAND:
            command = wparam & 0xFFFF
            if command == self.ID_UPDATE:
                self.owner.root.after(0, self.owner.on_update)
            elif command == self.ID_SHOW:
                self.owner.root.after(0, self.owner.on_show)
            elif command == self.ID_QUIT:
                self.owner.root.after(0, self.owner.on_quit)
            return 0
        return self.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _show_menu(self) -> None:
        point = self.wintypes.POINT()
        self.user32.GetCursorPos(self.ctypes.byref(point))
        # Use the readable tk menu. The stock Win32 popup follows the system menu
        # size, which stays unreadably small when the process is not DPI aware.
        self.owner.popup_menu(point.x, point.y)

    def stop(self) -> None:
        if self._nid is not None:
            self.shell32.Shell_NotifyIconW(self.NIM_DELETE, self.ctypes.byref(self._nid))
            self._nid = None
        if self.hwnd:
            self.user32.DestroyWindow(self.hwnd)
            self.hwnd = None
        if self._hicon:
            self.user32.DestroyIcon(self._hicon)
            self._hicon = None


def _linux_tray(owner: TrayIcon) -> object:
    try:
        return _GtkTray(owner)
    except Exception:
        return _LinuxTray(owner)


class _GtkTray:
    """Linux tray icon used on this desktop. Windows uses Shell_NotifyIcon."""

    def __init__(self, owner: TrayIcon) -> None:
        self.owner = owner
        self.icon = None

    def start(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk, GdkPixbuf

        if TRAY_PNG.is_file():
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(str(TRAY_PNG), 22, 22)
        else:
            pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 22, 22)
            pixbuf.fill(0xC9A227FF)
        icon = Gtk.StatusIcon.new_from_pixbuf(pixbuf)
        icon.set_tooltip_text("PoE2 Prices")
        icon.set_title("PoE2 Prices")
        icon.set_visible(True)
        icon.connect("popup-menu", self._on_popup)
        icon.connect("activate", lambda *_args: self.owner.on_show())
        self.icon = icon
        self._gtk = Gtk
        # Keep GTK events moving alongside the tkinter loop.
        self.owner.root.after(50, self._pump)

    def _pump(self) -> None:
        if self.icon is None:
            return
        while self._gtk.events_pending():
            self._gtk.main_iteration_do(False)
        self.owner.root.after(50, self._pump)

    def _on_popup(self, icon, button, activate_time) -> None:
        del icon, button, activate_time
        x = self.owner.root.winfo_pointerx()
        y = self.owner.root.winfo_pointery()
        self.owner.root.after(0, lambda: self.owner.popup_menu(x, y))

    def stop(self) -> None:
        if self.icon is not None:
            self.icon.set_visible(False)
            self.icon = None


class _LinuxTray:
    """XEmbed tray icon so the same menu can be used on this Linux desktop."""

    def __init__(self, owner: TrayIcon) -> None:
        self.owner = owner
        self.display = None
        self.window = None

    def start(self) -> None:
        import ctypes
        import ctypes.util

        lib_name = ctypes.util.find_library("X11")
        if not lib_name:
            raise OSError("libX11 is not available.")
        x11 = ctypes.cdll.LoadLibrary(lib_name)
        self.x11 = x11
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        display = x11.XOpenDisplay(None)
        if not display:
            raise OSError("Could not open the X display.")
        self.display = display

        x11.XDefaultScreen.argtypes = [ctypes.c_void_p]
        x11.XDefaultScreen.restype = ctypes.c_int
        screen = x11.XDefaultScreen(display)
        x11.XRootWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        x11.XRootWindow.restype = ctypes.c_ulong
        root = x11.XRootWindow(display, screen)

        x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x11.XInternAtom.restype = ctypes.c_ulong
        tray_atom = x11.XInternAtom(
            display, f"_NET_SYSTEM_TRAY_S{screen}".encode("ascii"), 0
        )
        x11.XGetSelectionOwner.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x11.XGetSelectionOwner.restype = ctypes.c_ulong
        tray = x11.XGetSelectionOwner(display, tray_atom)
        if not tray:
            raise OSError("No system tray is available.")

        x11.XCreateSimpleWindow.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_ulong,
            ctypes.c_ulong,
        ]
        x11.XCreateSimpleWindow.restype = ctypes.c_ulong
        window = x11.XCreateSimpleWindow(display, root, 0, 0, 24, 24, 0, 0, 0xC9A227)
        self.window = window
        klass = b"poe2-prices\0Poe2Prices\0"
        class_buf = ctypes.create_string_buffer(klass)
        x11.XChangeProperty.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        # XA_WM_CLASS = 67, XA_STRING = 31
        x11.XChangeProperty(display, window, 67, 31, 8, 0, class_buf, len(klass))
        x11.XStoreName.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_char_p]
        x11.XStoreName(display, window, b"PoE2 Prices")

        class XSizeHints(ctypes.Structure):
            _fields_ = [
                ("flags", ctypes.c_long),
                ("x", ctypes.c_int),
                ("y", ctypes.c_int),
                ("width", ctypes.c_int),
                ("height", ctypes.c_int),
                ("min_width", ctypes.c_int),
                ("min_height", ctypes.c_int),
                ("max_width", ctypes.c_int),
                ("max_height", ctypes.c_int),
                ("width_inc", ctypes.c_int),
                ("height_inc", ctypes.c_int),
                ("min_aspect_x", ctypes.c_int),
                ("min_aspect_y", ctypes.c_int),
                ("max_aspect_x", ctypes.c_int),
                ("max_aspect_y", ctypes.c_int),
                ("base_width", ctypes.c_int),
                ("base_height", ctypes.c_int),
                ("win_gravity", ctypes.c_int),
            ]

        hints = XSizeHints()
        hints.flags = 16 | 32  # PMinSize | PMaxSize
        hints.min_width = hints.max_width = 24
        hints.min_height = hints.max_height = 24
        x11.XSetWMNormalHints.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
        x11.XSetWMNormalHints(display, window, ctypes.byref(hints))

        # XFCE hides tray icons that omit _XEMBED_INFO.
        xembed = x11.XInternAtom(display, b"_XEMBED_INFO", 0)
        info = (ctypes.c_ulong * 2)(0, 1)
        x11.XChangeProperty(display, window, xembed, xembed, 32, 0, info, 2)

        opcode = x11.XInternAtom(display, b"_NET_SYSTEM_TRAY_OPCODE", 0)
        x11.XSelectInput.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_long]
        x11.XSelectInput(display, window, 1 << 2)  # ButtonPressMask
        x11.XMapRaised.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x11.XMapRaised(display, window)
        self._dock(tray, opcode, window)
        x11.XFlush.argtypes = [ctypes.c_void_p]
        x11.XFlush(display)
        self.owner.root.after(250, self._reveal)
        self.owner.root.after(40, self._pump)

    def _reveal(self) -> None:
        if not self.display or not self.window:
            return
        self.x11.XResizeWindow.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_uint,
            ctypes.c_uint,
        ]
        self.x11.XResizeWindow(self.display, self.window, 24, 24)
        self.x11.XMapRaised(self.display, self.window)
        self.x11.XFlush(self.display)

    def _dock(self, tray: int, opcode: int, window: int) -> None:
        import ctypes

        class XClientMessageEvent(ctypes.Structure):
            _fields_ = [
                ("type", ctypes.c_int),
                ("serial", ctypes.c_ulong),
                ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p),
                ("window", ctypes.c_ulong),
                ("message_type", ctypes.c_ulong),
                ("format", ctypes.c_int),
                ("data", ctypes.c_long * 5),
            ]

        event = XClientMessageEvent()
        event.type = 33  # ClientMessage
        event.display = self.display
        event.window = tray
        event.message_type = opcode
        event.format = 32
        event.data[0] = 0
        event.data[1] = 0  # SYSTEM_TRAY_REQUEST_DOCK
        event.data[2] = window
        self.x11.XSendEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_long,
            ctypes.c_void_p,
        ]
        self.x11.XSendEvent(self.display, tray, 0, 0, ctypes.byref(event))

    def _pump(self) -> None:
        if not self.display:
            return
        import ctypes

        class XButtonEvent(ctypes.Structure):
            _fields_ = [
                ("type", ctypes.c_int),
                ("serial", ctypes.c_ulong),
                ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p),
                ("window", ctypes.c_ulong),
                ("root", ctypes.c_ulong),
                ("subwindow", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("x", ctypes.c_int),
                ("y", ctypes.c_int),
                ("x_root", ctypes.c_int),
                ("y_root", ctypes.c_int),
                ("state", ctypes.c_uint),
                ("button", ctypes.c_uint),
                ("same_screen", ctypes.c_int),
            ]

        # XNextEvent writes a full XEvent, which is larger than XButtonEvent.
        raw = ctypes.create_string_buffer(256)
        event = XButtonEvent.from_buffer(raw)
        self.x11.XPending.argtypes = [ctypes.c_void_p]
        self.x11.XPending.restype = ctypes.c_int
        self.x11.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        while self.x11.XPending(self.display):
            self.x11.XNextEvent(self.display, raw)
            if event.type == 4 and event.button in (1, 3):
                self.owner.popup_menu(event.x_root, event.y_root)
        self.owner.root.after(40, self._pump)

    def stop(self) -> None:
        if self.display and self.window:
            self.x11.XDestroyWindow(self.display, self.window)
            self.x11.XCloseDisplay(self.display)
        self.display = None
        self.window = None
