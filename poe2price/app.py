"""Always-on-top Path of Exile 2 price overlay."""

from __future__ import annotations

import io
import math
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import ttk

try:
    from PIL import Image, ImageTk
except ImportError:  # Text prices still work when Pillow is not installed.
    Image = None  # type: ignore[assignment]
    ImageTk = None  # type: ignore[assignment]

from .clipboard import read_clipboard
from .hover import (
    HoverHotkey,
    CLOSE_HIDE,
    CLOSE_PROMPT,
    CLOSE_QUIT,
    load_close_action,
    load_just_meter,
    load_opacity,
    load_shortcut,
    load_window_geometry,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    poe2_is_focused,
    save_close_action,
    save_just_meter,
    save_opacity,
    save_shortcut,
    save_window_geometry,
    send_copy,
    shortcut_from_event,
    shortcut_is_safe,
)
from .icons import fetch_icon_bytes
from .ninja import LookupResult, PriceClient, PriceQuote, _fmt
from .parser import parse_item_text
from .search import hint_label, suggest
from .tray import TrayIcon
from .updater import check_and_install, restart_overlay


BG = "#16110c"
PANEL = "#221a13"
GOLD = "#e6c27a"
TEXT = "#f3ead7"
MUTED = "#b5a48a"
WARN = "#e0a15a"
BAD = "#e07a6a"
OK = "#9dcea0"
TRACK = "#3a2e22"
MARK = "#f3ead7"

# Same face, size, and weight as the main Divine price.
PRICE_FONT = ("Segoe UI", 22, "bold")
SMALL_FONT = ("Segoe UI", 10)

# Log scale so cheap currency and expensive uniques both move the bar.
# A full bar means 2,000 Divine Orbs. Prices at or below 0.001 Divine leave it empty.
BAR_MIN_DIVINE = 0.001
BAR_FULL_DIVINE = 2000.0
BAR_CAPTION = (
    "Full bar = 2,000 Divine Orbs (log scale). "
    "Marks show 1 Exalted Orb, 1 Chaos Orb, and 1 Divine. "
    "A darker transparent fill shows the rest of a stack."
)
ICON_SIZE = 36
BAR_LABEL = 16
BAR_TOP = 16
BAR_HEIGHT = 22
BAR_BOTTOM = 16
EXALTED_MARK = "#ffe08a"
CHAOS_MARK = "#b7d7a8"
# Darker than the price text so the filled bar stays distinct from the scale marks.
BAR_FILL = "#8a5a24"
# Extra stack value: darker amber, drawn see-through over the track.
BAR_STACK_RGB = (72, 42, 16)
BAR_STACK_ALPHA = 150
BAR_STACK_FALLBACK = "#5a3a1c"


def stack_bar_value(divine_value: float, stack_size: int | None) -> float | None:
    """Return the Divine value of the whole stack, or None when there is no extra stack."""
    if divine_value <= 0 or stack_size is None or stack_size <= 1:
        return None
    return divine_value * stack_size


def price_bar_fraction(divine_value: float) -> float:
    """Return how full the price bar is for a Divine Orb price."""
    if divine_value <= BAR_MIN_DIVINE:
        return 0.0
    if divine_value >= BAR_FULL_DIVINE:
        return 1.0
    span = math.log10(BAR_FULL_DIVINE) - math.log10(BAR_MIN_DIVINE)
    filled = math.log10(divine_value) - math.log10(BAR_MIN_DIVINE)
    return max(0.0, min(1.0, filled / span))


def one_divine_fraction() -> float:
    return price_bar_fraction(1.0)


def _place_scale_labels(
    marks: list[tuple[int, str]],
    width: int,
    measure: object,
) -> list[tuple[int, str]]:
    """Keep labels on their marks unless two labels would overlap."""
    placed: list[tuple[int, str, int, int]] = []
    for mark_x, text in marks:
        text_width = int(measure(text))  # type: ignore[operator]
        left = mark_x - text_width // 2
        if placed and left < placed[-1][3] + 6:
            left = placed[-1][3] + 6
        if left < 2:
            left = 2
        if left + text_width > width - 2:
            left = max(2, width - 2 - text_width)
        placed.append((left + text_width // 2, text, left, left + text_width))
    return [(center, text) for center, text, _left, _right in placed]


class OverlayApp:
    def __init__(
        self,
        client: PriceClient | None = None,
        league: str | None = None,
        watch_clipboard: bool = True,
    ) -> None:
        self.client = client or PriceClient()
        self.league = league
        self.watch_clipboard = watch_clipboard
        self._last_clipboard = ""
        self._busy = False
        self._hidden = False
        self._drag = (0, 0)
        self._bar_fraction = 0.0
        self._stack_fraction = 0.0
        self._stack_photo = None
        self._icon_photos: dict[str, object] = {}
        self.icons_loaded = False
        self._last_item_text = ""
        self.tray: TrayIcon | None = None
        self.tray_available = False
        self._confirm: tk.Toplevel | None = None
        self._window_icon = None
        self._hint_rows: list[dict] = []
        self._hint_job: str | None = None
        self.hover_mode = False
        self.hover_shortcut = load_shortcut()
        self.close_action = load_close_action()
        self.opacity = load_opacity()
        self.just_meter = load_just_meter()
        self._full_geometry: tuple[int, int, int, int] | None = None
        self._rebinding = False
        self._last_toggle = 0.0
        self._hotkey: HoverHotkey | None = None

        _enable_windows_dpi()
        self.root = tk.Tk()
        self.root.title("PoE2 Prices")
        self.root.configure(bg=BG)
        self.root.attributes("-topmost", True)
        self._apply_opacity()
        self.root.resizable(True, True)
        self.root.minsize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        width, height, pos_x, pos_y = load_window_geometry()
        self.root.geometry(f"{width}x{height}+{pos_x}+{pos_y}")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._set_window_icon()
        self._geometry_job: str | None = None
        self._wrap_labels: list[tk.Label] = []

        self._build()
        self.root.update_idletasks()
        self.root.bind("<Configure>", self._on_root_configure)
        if self.just_meter:
            self.root.after(0, self._apply_just_meter)
        self.root.after(200, self._boot)
        self.root.after(300, self._start_tray)
        if self.watch_clipboard:
            self.root.after(500, self._poll_clipboard)
        self.root.after(400, self._start_hover_hotkey)

    def _price_row(
        self, parent: tk.Widget, variable: tk.StringVar
    ) -> tuple[tk.Frame, tk.Label, tk.Label]:
        row = tk.Frame(parent, bg=BG)
        row.pack(anchor="w", fill="x", pady=0)
        icon = tk.Label(row, bg=BG)
        icon.pack(side="left", padx=(0, 8))
        label = tk.Label(
            row,
            textvariable=variable,
            bg=BG,
            fg=GOLD,
            font=PRICE_FONT,
            wraplength=360,
            justify="left",
            anchor="w",
        )
        label.pack(side="left", fill="x", expand=True)
        return row, icon, label

    def _build(self) -> None:
        self._style_tabs()
        title = tk.Frame(self.root, bg=PANEL, cursor="fleur")
        title.pack(fill="x")
        title.bind("<ButtonPress-1>", self._start_drag)
        title.bind("<B1-Motion>", self._on_drag)
        self.title_bar = title

        self.title_label = tk.Label(
            title,
            text="PoE2 item price",
            bg=PANEL,
            fg=GOLD,
            font=("Segoe UI", 12, "bold"),
            padx=12,
            pady=8,
        )
        self.title_label.pack(side="left")
        self.title_label.bind("<ButtonPress-1>", self._start_drag)
        self.title_label.bind("<B1-Motion>", self._on_drag)

        hide_btn = tk.Button(
            title,
            text="Hide",
            command=self.hide,
            bg=PANEL,
            fg=TEXT,
            relief="flat",
            activebackground=PANEL,
            activeforeground=GOLD,
            padx=10,
        )
        hide_btn.pack(side="right", padx=(0, 10), pady=6)
        self.hide_btn = hide_btn

        self.settings_btn = tk.Button(
            title,
            text="Settings",
            command=self._leave_just_meter,
            bg=PANEL,
            fg=TEXT,
            relief="flat",
            activebackground=PANEL,
            activeforeground=GOLD,
            padx=10,
        )

        close_btn = tk.Button(
            title,
            text="Close",
            command=self.on_close,
            bg=PANEL,
            fg=TEXT,
            relief="flat",
            activebackground=PANEL,
            activeforeground=GOLD,
            padx=10,
        )
        close_btn.pack(side="right", padx=6, pady=6)
        self.close_btn = close_btn

        footer = tk.Label(
            self.root,
            text="Drag the title bar to move. Resize from the edges. Close follows the Settings tab.",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 8),
            wraplength=420,
            justify="left",
            padx=10,
            pady=6,
        )
        footer.pack(fill="x", side="bottom")
        self.footer = footer
        self._wrap_labels.append(footer)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=(6, 4))

        price_tab = tk.Frame(self.notebook, bg=BG, padx=10, pady=8)
        search_tab = tk.Frame(self.notebook, bg=BG, padx=10, pady=8)
        hover_tab = tk.Frame(self.notebook, bg=BG, padx=10, pady=8)
        settings_tab = tk.Frame(self.notebook, bg=BG, padx=10, pady=8)
        self.notebook.add(price_tab, text="Price")
        self.notebook.add(search_tab, text="Search")
        self.notebook.add(hover_tab, text="Hover")
        self.notebook.add(settings_tab, text="Settings")

        self._build_price_tab(price_tab)
        self._build_search_tab(search_tab)
        self._build_hover_tab(hover_tab)
        self._build_settings_tab(settings_tab)

    def _style_tabs(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=PANEL,
            foreground=TEXT,
            padding=(12, 5),
            font=("Segoe UI", 10),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", "#3a2c1c")],
            foreground=[("selected", GOLD)],
        )
        style.configure(
            "TCombobox",
            fieldbackground=PANEL,
            background=PANEL,
            foreground=TEXT,
            arrowcolor=GOLD,
        )
        self.root.option_add("*TCombobox*Listbox.background", PANEL)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", GOLD)
        self.root.option_add("*TCombobox*Listbox.selectForeground", BG)

    def _note(self, parent: tk.Widget, text: str = "", variable: tk.StringVar | None = None) -> tk.Label:
        label = tk.Label(
            parent,
            text=text,
            textvariable=variable,
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9),
            wraplength=400,
            justify="left",
            anchor="w",
        )
        self._wrap_labels.append(label)
        return label

    def _build_price_tab(self, body: tk.Frame) -> None:
        self.name_var = tk.StringVar(value="Waiting for an item")
        name = tk.Label(
            body,
            textvariable=self.name_var,
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 14, "bold"),
            wraplength=400,
            justify="left",
            anchor="w",
        )
        name.pack(anchor="w", pady=(0, 2))
        self.name_label = name
        self._wrap_labels.append(name)

        self.price_var = tk.StringVar(value="—")
        self.price_row, self.price_icon, self.price_label = self._price_row(
            body, self.price_var
        )
        self.exalted_var = tk.StringVar(value="")
        self.exalted_row, self.exalted_icon, self.exalted_label = self._price_row(
            body, self.exalted_var
        )
        self.chaos_var = tk.StringVar(value="")
        self.chaos_row, self.chaos_icon, self.chaos_label = self._price_row(
            body, self.chaos_var
        )
        self._wrap_labels.extend(
            [self.price_label, self.exalted_label, self.chaos_label]
        )

        self.listings_var = tk.StringVar(value="")
        self.listings_label = tk.Label(
            body,
            textvariable=self.listings_var,
            bg=BG,
            fg=TEXT,
            font=SMALL_FONT,
            wraplength=400,
            justify="left",
            anchor="w",
        )
        self.listings_label.pack(anchor="w", pady=(4, 0))
        self._wrap_labels.append(self.listings_label)

        self.extra_var = tk.StringVar(value="")
        extra = tk.Label(
            body,
            textvariable=self.extra_var,
            bg=BG,
            fg=MUTED,
            font=SMALL_FONT,
            wraplength=400,
            justify="left",
            anchor="w",
        )
        extra.pack(anchor="w")
        self.extra_label = extra
        self._wrap_labels.append(extra)

        self.bar = tk.Canvas(
            body,
            height=BAR_LABEL + BAR_TOP + BAR_HEIGHT + BAR_BOTTOM,
            bg=BG,
            highlightthickness=0,
            bd=0,
        )
        self.bar.pack(fill="x", pady=(6, 2))
        self.bar.bind("<Configure>", lambda _event: self._draw_bar())

        self.bar_caption = self._note(body, BAR_CAPTION)
        self.bar_caption.pack(anchor="w")

        self.status_var = tk.StringVar(value="Loading poe.ninja prices…")
        self.status_label = self._note(body, variable=self.status_var)
        self.status_label.pack(anchor="w", pady=(4, 0))

        controls = tk.Frame(body, bg=BG)
        controls.pack(fill="x", pady=(6, 0))
        self.price_controls = controls
        tk.Label(controls, text="League", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(
            side="left"
        )
        self.league_var = tk.StringVar(value=self.league or "")
        self.league_box = ttk.Combobox(
            controls,
            textvariable=self.league_var,
            state="readonly",
            width=22,
        )
        self.league_box.pack(side="left", padx=8)
        self.league_box.bind("<<ComboboxSelected>>", self._on_league)
        tk.Button(
            controls,
            text="Refresh",
            command=self.refresh_prices,
            bg=PANEL,
            fg=TEXT,
            relief="flat",
            padx=8,
        ).pack(side="right")

    def _build_search_tab(self, body: tk.Frame) -> None:
        search_row = tk.Frame(body, bg=BG)
        search_row.pack(fill="x")
        self.search_var = tk.StringVar(value="")
        self.search_entry = tk.Entry(
            search_row,
            textvariable=self.search_var,
            bg=PANEL,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            font=("Segoe UI", 12),
        )
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.search_entry.bind("<KeyRelease>", self._on_search_typed)
        self.search_entry.bind("<Return>", self._on_search_submit)
        self.search_entry.bind("<Down>", self._focus_hints)
        tk.Button(
            search_row,
            text="Find",
            command=self._on_search_submit,
            bg=PANEL,
            fg=TEXT,
            relief="flat",
            padx=8,
        ).pack(side="right", padx=(8, 0))

        self.search_note = tk.StringVar(value="Type a name, a partial name, or a regex.")
        note = self._note(body, variable=self.search_note)
        note.configure(font=("Segoe UI", 8))
        note.pack(anchor="w", pady=(4, 0))

        self.hint_list = tk.Listbox(
            body,
            bg=PANEL,
            fg=TEXT,
            selectbackground=GOLD,
            selectforeground=BG,
            relief="flat",
            highlightthickness=0,
            font=("Segoe UI", 11),
            activestyle="none",
        )
        self.hint_list.pack(fill="both", expand=True, pady=(6, 0))
        self.hint_list.bind("<<ListboxSelect>>", self._on_hint_chosen)
        self.hint_list.bind("<Return>", self._on_hint_chosen)
        self.hint_list.bind("<Double-Button-1>", self._on_hint_chosen)

    def _build_hover_tab(self, body: tk.Frame) -> None:
        hint = self._note(body, "Hover an item in Path of Exile 2 and press Ctrl+C.")
        hint.pack(anchor="w")
        self.hint = hint

        hover_row = tk.Frame(body, bg=BG)
        hover_row.pack(fill="x", pady=(12, 0))
        self.hover_var = tk.StringVar(value=self._hover_label())
        self.hover_label = tk.Label(
            hover_row,
            textvariable=self.hover_var,
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        )
        self.hover_label.pack(side="left")
        tk.Button(
            hover_row,
            text="Change shortcut",
            command=self._begin_rebind,
            bg=PANEL,
            fg=TEXT,
            relief="flat",
            padx=8,
        ).pack(side="right")

        detail = self._note(
            body,
            "Hover mode sends Ctrl+C only while it is on and Path of Exile 2 is focused.",
        )
        detail.pack(anchor="w", pady=(12, 0))

    def _build_settings_tab(self, body: tk.Frame) -> None:
        tk.Label(
            body,
            text="Settings",
            bg=BG,
            fg=GOLD,
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        ).pack(anchor="w")
        prompt = self._note(body, "When Close or the window close button is used:")
        prompt.pack(anchor="w", pady=(4, 0))
        self.close_action_var = tk.StringVar(value=self.close_action)
        for value, label in (
            (CLOSE_HIDE, "Hide in tray"),
            (CLOSE_QUIT, "Close without asking"),
            (CLOSE_PROMPT, "Ask before closing"),
        ):
            tk.Radiobutton(
                body,
                text=label,
                value=value,
                variable=self.close_action_var,
                command=self._save_close_action,
                bg=BG,
                fg=TEXT,
                selectcolor=PANEL,
                activebackground=BG,
                activeforeground=GOLD,
                highlightthickness=0,
                anchor="w",
                font=("Segoe UI", 10),
            ).pack(anchor="w")
        self.opacity_label = tk.Label(
            body,
            text=self._opacity_text(),
            bg=BG,
            fg=GOLD,
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        )
        self.opacity_label.pack(anchor="w", pady=(14, 0))
        self.opacity_var = tk.DoubleVar(value=round(self.opacity * 100))
        self.opacity_scale = tk.Scale(
            body,
            from_=30,
            to=100,
            orient="horizontal",
            variable=self.opacity_var,
            command=self._on_opacity,
            showvalue=False,
            bg=GOLD,
            fg=TEXT,
            troughcolor="#5a4630",
            highlightthickness=0,
            activebackground=MARK,
            sliderrelief="raised",
            width=16,
            sliderlength=22,
            length=220,
        )
        self.opacity_scale.pack(anchor="w", fill="x", pady=(4, 0))
        self.just_meter_var = tk.BooleanVar(value=self.just_meter)
        tk.Checkbutton(
            body,
            text="Just meter",
            variable=self.just_meter_var,
            command=self._on_just_meter,
            bg=BG,
            fg=TEXT,
            selectcolor=PANEL,
            activebackground=BG,
            activeforeground=GOLD,
            highlightthickness=0,
            anchor="w",
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(14, 0))
        meter_note = self._note(
            body,
            "Just meter shows only the price and the progress bar. Settings on the title bar turns it off.",
        )
        meter_note.pack(anchor="w", pady=(2, 0))
        saved = self._note(
            body,
            "The window size is saved when you resize it. The tray Quit command still exits immediately.",
        )
        saved.pack(anchor="w", pady=(12, 0))

    def _opacity_text(self) -> str:
        return f"Opacity {round(self.opacity * 100)}%"

    def _apply_opacity(self) -> None:
        try:
            self.root.attributes("-alpha", self.opacity)
        except tk.TclError:
            pass
        if self._confirm is not None and self._confirm.winfo_exists():
            try:
                self._confirm.attributes("-alpha", self.opacity)
            except tk.TclError:
                pass

    def _on_opacity(self, value: str) -> None:
        self.opacity = save_opacity(float(value) / 100.0)
        self.opacity_label.configure(text=self._opacity_text())
        self._apply_opacity()

    def _on_just_meter(self) -> None:
        self.just_meter = save_just_meter(bool(self.just_meter_var.get()))
        self._apply_just_meter()

    def _leave_just_meter(self) -> None:
        self.just_meter = save_just_meter(False)
        self.just_meter_var.set(False)
        self._apply_just_meter()
        self.notebook.select(3)

    def _apply_just_meter(self) -> None:
        if self.just_meter:
            if self._full_geometry is None:
                self._full_geometry = (
                    self.root.winfo_width(),
                    self.root.winfo_height(),
                    self.root.winfo_x(),
                    self.root.winfo_y(),
                )
            self._show_price_tab()
            self.hide_btn.pack_forget()
            self.footer.pack_forget()
            self.settings_btn.pack(side="right", padx=6, pady=6)
            for widget in (
                self.listings_label,
                self.extra_label,
                self.bar_caption,
                self.status_label,
                self.price_controls,
            ):
                widget.pack_forget()
            self._set_tab_strip_visible(False)
            self.root.minsize(320, 180)
            self.root.update_idletasks()
            meter_bottom = (
                self.bar.winfo_rooty() + self.bar.winfo_height() - self.root.winfo_rooty()
            )
            height = max(meter_bottom + 16, 180)
            self.root.geometry(
                f"{max(self.root.winfo_width(), 360)}x{height}"
                f"+{self.root.winfo_x()}+{self.root.winfo_y()}"
            )
            return

        self.settings_btn.pack_forget()
        self.close_btn.pack_forget()
        self.hide_btn.pack(side="right", padx=(0, 10), pady=6)
        self.close_btn.pack(side="right", padx=6, pady=6)
        self.footer.pack(fill="x", side="bottom")
        self.listings_label.pack(anchor="w", pady=(4, 0), before=self.bar)
        self.extra_label.pack(anchor="w", before=self.bar)
        self.bar_caption.pack(anchor="w")
        self.status_label.pack(anchor="w", pady=(4, 0))
        self.price_controls.pack(fill="x", pady=(6, 0))
        self._set_tab_strip_visible(True)
        self.root.minsize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        if self._full_geometry is not None:
            width, height, pos_x, pos_y = self._full_geometry
            self.root.geometry(f"{width}x{height}+{pos_x}+{pos_y}")
            self._full_geometry = None

    def _set_tab_strip_visible(self, visible: bool) -> None:
        style = ttk.Style(self.root)
        if visible:
            if hasattr(self, "_tab_layout"):
                style.layout("TNotebook.Tab", self._tab_layout)
            self.notebook.pack_configure(padx=8, pady=(6, 4))
            return
        if not hasattr(self, "_tab_layout"):
            self._tab_layout = style.layout("TNotebook.Tab")
        style.layout("TNotebook.Tab", [])
        self.notebook.pack_configure(padx=4, pady=4)

    def _show_price_tab(self) -> None:
        self.notebook.select(0)

    def _on_root_configure(self, event: tk.Event) -> None:
        if event.widget is not self.root:
            return
        self._sync_wrap()
        if self._geometry_job is not None:
            self.root.after_cancel(self._geometry_job)
        self._geometry_job = self.root.after(400, self._persist_geometry)

    def _sync_wrap(self) -> None:
        width = max(self.root.winfo_width() - 48, 160)
        for label in self._wrap_labels:
            label.configure(wraplength=width)

    def _persist_geometry(self) -> None:
        self._geometry_job = None
        if self._hidden or not self.root.winfo_viewable() or self.just_meter:
            return
        save_window_geometry(
            self.root.winfo_width(),
            self.root.winfo_height(),
            self.root.winfo_x(),
            self.root.winfo_y(),
        )

    def _photo_for(self, currency_name: str) -> object | None:
        if Image is None or ImageTk is None:
            return None
        url = self.client.currency_icon_url(currency_name)
        if not url:
            return None
        if url in self._icon_photos:
            return self._icon_photos[url]
        data = fetch_icon_bytes(url, self.client.cache_dir)
        if not data:
            return None
        try:
            image = Image.open(io.BytesIO(data)).convert("RGBA")
            image.thumbnail((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(image)
        except OSError:
            return None
        self._icon_photos[url] = photo
        return photo

    def _set_icon(self, label: tk.Label, currency_name: str | None) -> bool:
        photo = self._photo_for(currency_name) if currency_name else None
        if photo is None:
            label.configure(image="")
            label.image = None  # type: ignore[attr-defined]
            return False
        label.configure(image=photo)
        label.image = photo  # type: ignore[attr-defined]
        return True

    def _draw_bar(self) -> None:
        width = max(self.bar.winfo_width(), 1)
        height = BAR_LABEL + BAR_TOP + BAR_HEIGHT + BAR_BOTTOM
        self.bar.delete("all")
        bar_top = BAR_LABEL + BAR_TOP
        bar_bottom = bar_top + BAR_HEIGHT
        self.bar.create_rectangle(0, bar_top, width, bar_bottom, fill=TRACK, outline=MUTED)
        stack_width = int(width * self._stack_fraction)
        fill_width = int(width * self._bar_fraction)
        if stack_width > fill_width:
            self._draw_stack_fill(stack_width, bar_top, bar_bottom)
        if fill_width > 0:
            self.bar.create_rectangle(
                1, bar_top + 1, fill_width, bar_bottom - 1, fill=BAR_FILL, outline=""
            )

        marks = self._scale_marks()
        label_font = ("Segoe UI", 8, "bold")
        placed = _place_scale_labels(
            [
                (self._mark_x(width, divine_value), label)
                for label, divine_value, _color in marks
            ],
            width,
            lambda text: self._label_width(text, label_font),
        )
        for (label, divine_value, color), (label_x, _label) in zip(marks, placed):
            mark_x = self._mark_x(width, divine_value)
            self.bar.create_line(mark_x, bar_top, mark_x, bar_bottom, fill=color, width=2)
            self.bar.create_text(
                label_x,
                8,
                text=label,
                fill=color,
                font=label_font,
                anchor="center",
            )

        mark_x = self._mark_x(width, 1.0)
        # Down arrow above the bar, up arrow below the bar, at the 1 Divine mark.
        self.bar.create_polygon(
            mark_x - 7,
            BAR_LABEL + 2,
            mark_x + 7,
            BAR_LABEL + 2,
            mark_x,
            bar_top - 2,
            fill=MARK,
            outline=MARK,
        )
        self.bar.create_polygon(
            mark_x - 7,
            height - 2,
            mark_x + 7,
            height - 2,
            mark_x,
            bar_bottom + 2,
            fill=MARK,
            outline=MARK,
        )
        self.bar.create_line(mark_x, bar_top, mark_x, bar_bottom, fill=MARK, width=2)

    def _scale_marks(self) -> list[tuple[str, float, str]]:
        marks: list[tuple[str, float, str]] = []
        exalted = self.client.currency_divine_value("Exalted Orb")
        chaos = self.client.currency_divine_value("Chaos Orb")
        if exalted and exalted > 0:
            marks.append(("1 Exalted", exalted, EXALTED_MARK))
        if chaos and chaos > 0:
            marks.append(("1 Chaos", chaos, CHAOS_MARK))
        marks.append(("1 Divine", 1.0, MARK))
        marks.sort(key=lambda row: row[1])
        return marks

    def _mark_x(self, width: int, divine_value: float) -> int:
        mark_x = int(width * price_bar_fraction(divine_value))
        return min(max(mark_x, 8), width - 8)

    def _label_width(self, text: str, font: tuple[str, int, str]) -> int:
        return tkfont.Font(root=self.root, font=font).measure(text)

    def _draw_stack_fill(self, stack_width: int, bar_top: int, bar_bottom: int) -> None:
        """Draw the rest of the stack as a darker transparent fill behind the solid bar."""
        inner_top = bar_top + 1
        inner_bottom = bar_bottom - 1
        height = max(inner_bottom - inner_top, 1)
        width = max(stack_width - 1, 1)
        if Image is not None and ImageTk is not None:
            image = Image.new("RGBA", (width, height), (*BAR_STACK_RGB, BAR_STACK_ALPHA))
            self._stack_photo = ImageTk.PhotoImage(image)
            self.bar.create_image(1, inner_top, image=self._stack_photo, anchor="nw")
            return
        self._stack_photo = None
        self.bar.create_rectangle(
            1, inner_top, stack_width, inner_bottom, fill=BAR_STACK_FALLBACK, outline=""
        )

    def _set_bar(self, divine_value: float | None, stack_size: int | None = None) -> None:
        self._bar_fraction = 0.0 if divine_value is None else price_bar_fraction(divine_value)
        stack_value = None if divine_value is None else stack_bar_value(divine_value, stack_size)
        self._stack_fraction = 0.0 if stack_value is None else price_bar_fraction(stack_value)
        self._draw_bar()

    def _clear_price_lines(self) -> None:
        self.exalted_var.set("")
        self.chaos_var.set("")
        self.listings_var.set("")
        self.extra_var.set("")
        self._set_icon(self.price_icon, None)
        self._set_icon(self.exalted_icon, None)
        self._set_icon(self.chaos_icon, None)
        self.icons_loaded = False
        self._set_bar(None)

    def _boot(self) -> None:
        def work() -> None:
            try:
                leagues = self.client.list_leagues()
                names = [row["id"] for row in leagues]
                chosen = self.league or (names[0] if names else "")
                self.client.ensure_loaded(chosen)
                self.root.after(0, lambda: self._boot_ok(names, chosen))
            except Exception as exc:  # noqa: BLE001 — show the failure in the overlay
                self.root.after(0, lambda: self._boot_fail(str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _boot_ok(self, names: list[str], chosen: str) -> None:
        self.league = chosen
        self.league_box["values"] = names
        self.league_var.set(chosen)
        self.status_var.set(f"Watching the clipboard · {chosen} · poe.ninja")
        self.status_label.configure(fg=MUTED)
        self._draw_bar()

    def _boot_fail(self, message: str) -> None:
        self.status_var.set(f"poe.ninja unreachable: {message}")
        self.status_label.configure(fg=BAD)
        self.price_var.set("No price")
        self.price_label.configure(fg=BAD)
        self._clear_price_lines()

    def _on_league(self, _event: object = None) -> None:
        self.league = self.league_var.get()
        self.refresh_prices()

    def refresh_prices(self) -> None:
        self.update_prices()

    def update_prices(self) -> None:
        """Refresh poe.ninja prices and redraw the current item."""
        league = self.league_var.get() or self.league
        if not league:
            return
        self.status_var.set("Updating prices from poe.ninja…")
        item_text = self._last_item_text

        def work() -> None:
            try:
                self.client.ensure_loaded(league, force=True)
                result = None
                if item_text:
                    item = parse_item_text(item_text)
                    if item is not None:
                        result = self.client.lookup(item, league=league)
                self.root.after(0, lambda: self._update_done(league, result))
            except Exception as exc:  # noqa: BLE001
                self.root.after(0, lambda: self._boot_fail(str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def install_update(self) -> None:
        """Download the newest stable GitHub release and restart if one was installed."""
        self.show()
        self.status_var.set("Checking GitHub for the newest stable release…")
        self.status_label.configure(fg=MUTED)

        def work() -> None:
            result = check_and_install()
            self.root.after(0, lambda: self._update_install_done(result))

        threading.Thread(target=work, daemon=True).start()

    def _update_install_done(self, result) -> None:
        self.status_var.set(result.message)
        if result.status == "installed":
            self.status_label.configure(fg=OK)
            self.root.after(400, restart_overlay)
            return
        if result.status == "up_to_date":
            self.status_label.configure(fg=OK)
            return
        self.status_label.configure(fg=WARN)

    def _update_done(self, league: str, result: LookupResult | None) -> None:
        if result is not None:
            self.show_lookup(result)
            return
        self.status_var.set(f"Prices updated · {league}")
        self.status_label.configure(fg=OK)

    def _start_tray(self) -> None:
        tray = TrayIcon(
            self.root,
            on_show=self.show,
            on_update=self.install_update,
            on_quit=self.quit,
        )
        if tray.start():
            self.tray = tray
            self.tray_available = True
            return
        self.tray_available = False
        current = self.status_var.get()
        self.status_var.set(f"{current} · tray unavailable, use the overlay window")

    def _set_window_icon(self) -> None:
        icon_path = Path(__file__).resolve().parent.parent / "assets" / "tray-icon.png"
        if not icon_path.is_file():
            return
        try:
            photo = tk.PhotoImage(file=str(icon_path))
        except tk.TclError:
            return
        self._window_icon = photo
        self.root.iconphoto(True, photo)

    def _save_close_action(self) -> None:
        self.close_action = save_close_action(self.close_action_var.get())

    def on_close(self) -> None:
        """Close or the window close button follows the Settings choice."""
        if self.close_action == CLOSE_QUIT:
            self.quit()
            return
        if self.close_action == CLOSE_PROMPT:
            self.confirm_quit()
            return
        self.hide()

    def confirm_quit(self) -> None:
        """Ask before quitting. Cancel leaves the overlay running."""
        if self._confirm is not None and self._confirm.winfo_exists():
            self._confirm.lift()
            self._confirm.focus_force()
            return
        self.show()
        dialog = tk.Toplevel(self.root)
        dialog.title("Close PoE2 Prices")
        dialog.configure(bg=BG)
        dialog.attributes("-topmost", True)
        try:
            dialog.attributes("-alpha", self.opacity)
        except tk.TclError:
            pass
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.protocol("WM_DELETE_WINDOW", lambda: self._dismiss_confirm(False))
        self._confirm = dialog

        frame = tk.Frame(dialog, bg=BG, padx=18, pady=16)
        frame.pack(fill="both", expand=True)
        tk.Label(
            frame,
            text="Close the overlay?",
            bg=BG,
            fg=GOLD,
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w")
        tk.Label(
            frame,
            text="The price overlay will quit. Cancel leaves it running.",
            bg=BG,
            fg=TEXT,
            font=("Segoe UI", 10),
            wraplength=320,
            justify="left",
        ).pack(anchor="w", pady=(8, 14))

        buttons = tk.Frame(frame, bg=BG)
        buttons.pack(fill="x")
        tk.Button(
            buttons,
            text="Cancel",
            command=lambda: self._dismiss_confirm(False),
            bg=PANEL,
            fg=TEXT,
            relief="flat",
            padx=12,
            pady=4,
        ).pack(side="right")
        tk.Button(
            buttons,
            text="Quit",
            command=lambda: self._dismiss_confirm(True),
            bg=PANEL,
            fg=BAD,
            relief="flat",
            padx=12,
            pady=4,
        ).pack(side="right", padx=(0, 8))

        dialog.bind("<Escape>", lambda _event: self._dismiss_confirm(False))
        dialog.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - dialog.winfo_width()) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - dialog.winfo_height()) // 3)
        dialog.geometry(f"+{x}+{y}")
        dialog.grab_set()
        dialog.focus_force()

    def _dismiss_confirm(self, confirmed: bool) -> None:
        dialog = self._confirm
        self._confirm = None
        if dialog is not None and dialog.winfo_exists():
            try:
                dialog.grab_release()
            except tk.TclError:
                pass
            dialog.destroy()
        if confirmed:
            self.quit()

    def quit(self) -> None:
        if self._confirm is not None and self._confirm.winfo_exists():
            self._dismiss_confirm(False)
        if self.tray is not None:
            self.tray.stop()
            self.tray = None
        if self._hotkey is not None:
            self._hotkey.stop()
            self._hotkey = None
        self.hover_mode = False
        self.root.destroy()

    def _show_quote_lines(self, quote: PriceQuote, stack_size: int | None = None) -> None:
        self.price_var.set(quote.format_primary())
        self.price_label.configure(fg=GOLD)
        loaded = [
            self._set_icon(self.price_icon, quote.primary_currency),
        ]
        if quote.exalted_value is not None:
            self.exalted_var.set(f"{_fmt(quote.exalted_value)} Exalted Orb")
            loaded.append(self._set_icon(self.exalted_icon, "Exalted Orb"))
        else:
            self.exalted_var.set("")
            self._set_icon(self.exalted_icon, None)
        if quote.chaos_value is not None:
            self.chaos_var.set(f"{_fmt(quote.chaos_value)} Chaos Orb")
            loaded.append(self._set_icon(self.chaos_icon, "Chaos Orb"))
        else:
            self.chaos_var.set("")
            self._set_icon(self.chaos_icon, None)
        self.icons_loaded = bool(loaded) and all(loaded)
        if quote.listing_count:
            self.listings_var.set(f"{quote.listing_count} listings")
        else:
            self.listings_var.set("")

        extras: list[str] = []
        if quote.variant:
            extras.append(f"variant {quote.variant}")
        for alt in quote.alternatives[:3]:
            extras.append(f"{alt.variant or alt.base_type}: {alt.format_primary()}")
        self.extra_var.set(" · ".join(extras))
        self._set_bar(quote.primary_value, stack_size)

    def _fit_window(self) -> None:
        self._sync_wrap()
        self._draw_bar()

    def _on_search_typed(self, event: tk.Event | None = None) -> None:
        if event is not None and event.keysym in {"Return", "Down", "Up", "Escape"}:
            return
        if self._hint_job is not None:
            self.root.after_cancel(self._hint_job)
        self._hint_job = self.root.after(80, self._refresh_hints)

    def _refresh_hints(self) -> None:
        self._hint_job = None
        query = self.search_var.get()
        if not query.strip():
            self._hint_rows = []
            self.hint_list.delete(0, "end")
            self.search_note.set("Type a name, a partial name, or a regex.")
            return
        try:
            rows = self.client.catalog()
        except Exception:
            rows = []
        if not rows:
            self._hint_rows = []
            self.hint_list.delete(0, "end")
            self.search_note.set("Prices are still loading.")
            return
        hints, note = suggest(query, rows)
        self._hint_rows = hints
        self.hint_list.delete(0, "end")
        for row in hints:
            self.hint_list.insert("end", hint_label(row))
        if hints:
            self.search_note.set(f"{note} · {len(hints)} suggestion{'s' if len(hints) != 1 else ''}")
        else:
            self.search_note.set(f"{note or 'Name match'} · no suggestions")

    def _focus_hints(self, _event: tk.Event | None = None) -> str:
        if self.hint_list.size() == 0:
            return "break"
        self.hint_list.focus_set()
        self.hint_list.selection_clear(0, "end")
        self.hint_list.selection_set(0)
        self.hint_list.activate(0)
        return "break"

    def _on_search_submit(self, _event: tk.Event | None = None) -> None:
        self._refresh_hints()
        if self._hint_rows:
            self._show_hint(0)
            return
        query = self.search_var.get().strip()
        if query:
            self._lookup_search_name(query)

    def _on_hint_chosen(self, _event: tk.Event | None = None) -> None:
        selection = self.hint_list.curselection()
        if not selection:
            return
        self._show_hint(int(selection[0]))

    def _show_hint(self, index: int) -> None:
        if index < 0 or index >= len(self._hint_rows):
            return
        row = self._hint_rows[index]
        self.search_var.set(str(row.get("name") or ""))
        league = self.league_var.get() or self.league

        def work() -> None:
            try:
                if league:
                    self.client.ensure_loaded(league)
                result = self.client.lookup_row(row, league=league)
            except Exception as exc:  # noqa: BLE001
                result = LookupResult(
                    status="unreachable",
                    message=str(exc),
                    item_name=str(row.get("name") or ""),
                    league=league or "",
                )
            self.root.after(0, lambda: self.show_lookup(result))

        threading.Thread(target=work, daemon=True).start()

    def _lookup_search_name(self, name: str) -> None:
        league = self.league_var.get() or self.league

        def work() -> None:
            try:
                result = self.client.lookup_name(name, league=league)
            except Exception as exc:  # noqa: BLE001
                result = LookupResult(
                    status="unreachable",
                    message=str(exc),
                    item_name=name,
                    league=league or "",
                )
            self.root.after(0, lambda: self.show_lookup(result))

        threading.Thread(target=work, daemon=True).start()

    def _hover_label(self) -> str:
        state = "on" if self.hover_mode else "off"
        return f"Hover mode: {state} · {self.hover_shortcut}"

    def _refresh_hover_label(self) -> None:
        self.hover_var.set(self._hover_label())
        self.hover_label.configure(fg=OK if self.hover_mode else MUTED)

    def _start_hover_hotkey(self) -> None:
        hotkey = HoverHotkey(lambda: self.root.after(0, self.toggle_hover))
        hotkey.start(self.hover_shortcut)
        self._hotkey = hotkey

    def toggle_hover(self) -> None:
        if self._rebinding:
            return
        now = time.time()
        if now - self._last_toggle < 0.35:
            return
        self._last_toggle = now
        self.hover_mode = not self.hover_mode
        self._refresh_hover_label()
        if self.hover_mode:
            self.status_var.set(
                f"Hover mode on. Scanning while Path of Exile 2 is focused · {self.hover_shortcut}"
            )
            self.status_label.configure(fg=OK)
            self.root.after(200, self._hover_scan)
        else:
            self.status_var.set(f"Hover mode off · {self.hover_shortcut}")
            self.status_label.configure(fg=MUTED)

    def _hover_scan(self) -> None:
        if not self.hover_mode:
            return
        if poe2_is_focused():
            try:
                send_copy()
            except Exception:
                pass
        self.root.after(500, self._hover_scan)

    def _begin_rebind(self) -> None:
        self._rebinding = True
        self.hover_var.set("Press the new hover shortcut. Esc cancels.")
        self.hover_label.configure(fg=GOLD)
        self.root.bind("<KeyPress>", self._on_rebind_key)
        self.root.focus_force()

    def _on_rebind_key(self, event: tk.Event) -> str:
        if event.keysym == "Escape":
            self._finish_rebind(self.hover_shortcut)
            return "break"
        shortcut = shortcut_from_event(event.keysym, int(event.state))
        if not shortcut:
            return "break"
        if not shortcut_is_safe(shortcut):
            self.hover_var.set(f"{shortcut} is used by Path of Exile 2. Press another key.")
            return "break"
        save_shortcut(shortcut)
        self._finish_rebind(shortcut)
        return "break"

    def _finish_rebind(self, shortcut: str) -> None:
        self._rebinding = False
        self.hover_shortcut = shortcut
        self.root.unbind("<KeyPress>")
        if self._hotkey is not None:
            self._hotkey.set_shortcut(shortcut)
        self._refresh_hover_label()

    def show_lookup(self, result: LookupResult) -> None:
        # Keep Path of Exile 2 focused while hover mode is scanning.
        if self._hidden:
            self.show()
        self._show_price_tab()
        self.name_var.set(result.item_name)
        if result.status == "priced" and result.quote:
            quote = result.quote
            self._show_quote_lines(quote, result.stack_size)
            age = max(0, int(time.time() - quote.fetched_at))
            self.status_var.set(
                f"{result.message} · {quote.league} · {quote.category} · {age}s ago"
            )
            self.status_label.configure(fg=OK if not quote.stale else WARN)
            print(
                f"shown: {result.item_name} · {quote.format_primary()}",
                flush=True,
            )
            self._fit_window()
            return

        self._clear_price_lines()
        if result.status == "unreachable":
            self.price_var.set("poe.ninja unreachable")
            self.price_label.configure(fg=BAD)
            self.status_var.set(result.message)
            self.status_label.configure(fg=BAD)
        else:
            self.price_var.set("No price")
            self.price_label.configure(fg=WARN)
            self.status_var.set(result.message)
            self.status_label.configure(fg=WARN)
        self._fit_window()

    def lookup_text(self, text: str) -> LookupResult | None:
        item = parse_item_text(text)
        if item is None:
            return None
        self._last_item_text = text
        result = self.client.lookup(item, league=self.league)
        self.show_lookup(result)
        return result

    def _poll_clipboard(self) -> None:
        if not self._busy:
            try:
                text = read_clipboard()
            except Exception:
                text = self._last_clipboard
            if text and text != self._last_clipboard:
                self._last_clipboard = text
                item = parse_item_text(text)
                if item is not None:
                    self._last_item_text = text
                    self._busy = True
                    self.status_var.set(f"Looking up {item.display_name}…")

                    def work() -> None:
                        try:
                            result = self.client.lookup(item, league=self.league)
                        except Exception as exc:  # noqa: BLE001
                            result = LookupResult(
                                status="unreachable",
                                message=str(exc),
                                item_name=item.display_name,
                                league=self.league or "",
                            )
                        self.root.after(0, lambda: self._finish_lookup(result))

                    threading.Thread(target=work, daemon=True).start()
        self.root.after(400, self._poll_clipboard)

    def _finish_lookup(self, result: LookupResult) -> None:
        self._busy = False
        self.show_lookup(result)

    def hide(self) -> None:
        self._hidden = True
        self.root.withdraw()

    def show(self) -> None:
        self._hidden = False
        self.root.deiconify()
        self.root.attributes("-topmost", True)
        self._apply_opacity()
        self.root.lift()

    def _start_drag(self, event: tk.Event) -> None:
        self._drag = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _on_drag(self, event: tk.Event) -> None:
        x = event.x_root - self._drag[0]
        y = event.y_root - self._drag[1]
        self.root.geometry(f"+{x}+{y}")

    def run(self) -> None:
        self.root.mainloop()


def _enable_windows_dpi() -> None:
    """Draw menus and text at the real Windows scale instead of a tiny bitmap stretch."""
    if sys.platform != "win32":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def run_overlay(league: str | None = None) -> None:
    OverlayApp(league=league).run()
