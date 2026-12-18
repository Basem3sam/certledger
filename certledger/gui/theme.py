"""Colours, fonts and ttk styles (one place, so the whole app looks consistent).

Two palettes (light / dark) share the same keys. ``COLORS`` always holds the active one and is
updated *in place* by :func:`set_mode`, so ``from .theme import COLORS`` keeps working after a switch.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Dict, Optional

LIGHT: Dict[str, str] = {
    "bg": "#F5F6FA",            # window background
    "card": "#FFFFFF",          # cards, tables, inputs
    # NOTE: every value is unique within a palette on purpose: retheme_widgets() maps colours by value,
    # so two roles sharing one hex would be switched to the same colour. (hence the near-whites)
    "header_bg": "#FEFEFF",
    "header_fg": "#0F172A",
    "header_muted": "#667085",
    "primary": "#4F46E5",       # indigo accent (buttons, filled shapes)
    "primary_dark": "#4338CA",  # hover / pressed
    "primary_light": "#E0E7FF",
    "accent": "#4A41DF",        # accent used as TEXT colour (contrast-safe on cards)
    "on_primary": "#FDFDFF",
    "text": "#111827",
    "muted": "#5B6475",
    "border": "#E2E5EE",
    "err": "#B42318",
    "err_bg": "#FEE4E2",
    "err_hover": "#FECDCA",
    "warn": "#B54708",
    "warn_bg": "#FEF0C7",
    "info": "#3538CD",
    "info_bg": "#EEF0FF",
    "info_border": "#C7D2FE",
    "ok": "#067647",
    "ok_bg": "#D1FADF",
    "select": "#DDE3FF",
    "heading": "#F1F3F9",
    "surface": "#EEF0F6",       # secondary buttons
    "surface_hover": "#E3E6EF",
    "disabled_fg": "#9CA3AF",
    "tooltip_bg": "#1F2937",
    "tooltip_fg": "#F9FAFB",
}

DARK: Dict[str, str] = {
    "bg": "#0F1117",
    "card": "#171A23",
    "header_bg": "#13161F",
    "header_fg": "#F3F4F6",
    "header_muted": "#98A2B3",
    "primary": "#5B5FEF",
    "primary_dark": "#4B4FD6",
    "primary_light": "#272B5E",
    "accent": "#A5B4FC",
    "on_primary": "#FFFFFF",
    "text": "#E5E7EB",
    "muted": "#9CA3AF",
    "border": "#2A2F3D",
    "err": "#F97066",
    "err_bg": "#3A1D1D",
    "err_hover": "#4A2424",
    "warn": "#FDB022",
    "warn_bg": "#3A2C12",
    "info": "#B4C0FD",
    "info_bg": "#1C1F42",
    "info_border": "#343A7A",
    "ok": "#47CD89",
    "ok_bg": "#10301F",
    "select": "#2B2F6B",
    "heading": "#1E2230",
    "surface": "#222634",
    "surface_hover": "#2D3246",
    "disabled_fg": "#5B6272",
    "tooltip_bg": "#E4E7EC",
    "tooltip_fg": "#111827",
}

PALETTES: Dict[str, Dict[str, str]] = {"light": LIGHT, "dark": DARK}

COLORS: Dict[str, str] = dict(LIGHT)      # the active palette (mutated in place by set_mode)
SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24}

_state = {"mode": "light", "fonts": None}

# Fonts that can show Arabic come first for the data font.
_UI_FONTS = ("Segoe UI", "Tahoma", "SF Pro Text", "Helvetica Neue", "Noto Sans", "DejaVu Sans", "Arial")
_MONO_FONTS = ("Consolas", "Cascadia Mono", "Menlo", "DejaVu Sans Mono", "Liberation Mono", "Courier New")


def current_mode() -> str:
    return _state["mode"]


def set_mode(mode: str) -> Dict[str, str]:
    """Activate a palette. Returns a copy of the palette that was active before (for :func:`retheme_widgets`)."""
    old = dict(COLORS)
    mode = mode if mode in PALETTES else "light"
    COLORS.clear()
    COLORS.update(PALETTES[mode])
    _state["mode"] = mode
    return old


class Fonts:
    """The fonts used by the app. `family` is a font that can show Arabic."""

    def __init__(self, root: tk.Misc) -> None:
        have = set(tkfont.families(root))
        self.family = next((f for f in _UI_FONTS if f in have), "TkDefaultFont")
        self.mono_family = next((f for f in _MONO_FONTS if f in have), "TkFixedFont")
        mk = lambda **kw: tkfont.Font(root=root, family=self.family, **kw)   # noqa: E731
        self.tiny = mk(size=9)
        self.base = mk(size=11)
        self.small = mk(size=10)
        self.bold = mk(size=11, weight="bold")
        self.small_bold = mk(size=10, weight="bold")
        self.heading = mk(size=13, weight="bold")
        self.title = mk(size=18, weight="bold")
        self.stat = mk(size=20, weight="bold")
        self.mono = tkfont.Font(root=root, family=self.mono_family, size=11)


def get_fonts() -> Optional[Fonts]:
    """The fonts created by the last :func:`apply_theme` call (None before that)."""
    return _state["fonts"]


def _fixed_map(style: ttk.Style, option: str):
    """Work around the Tk 8.6.9 Treeview bug that ignores row tag colours."""
    return [e for e in style.map("Treeview", query_opt=option) if e[:2] != ("!disabled", "!selected")]


def apply_theme(root: tk.Misc, mode: Optional[str] = None) -> Fonts:
    """Create the fonts and ttk styles for the whole app. Returns the fonts.

    `mode` ("light" / "dark") switches the palette first; None keeps the active one.
    Calling it again (after a palette switch) restyles every ttk widget; fonts are reused.
    """
    if mode is not None:
        set_mode(mode)
    C = COLORS
    f = getattr(root, "_certledger_fonts", None)
    if f is None:
        f = Fonts(root)
        root._certledger_fonts = f                       # type: ignore[attr-defined]
    _state["fonts"] = f

    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    root.configure(background=C["bg"])
    root.option_add("*Font", f.base)
    root.option_add("*TCombobox*Listbox.font", f.base)
    root.option_add("*TCombobox*Listbox.background", C["card"])
    root.option_add("*TCombobox*Listbox.foreground", C["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["select"])
    root.option_add("*TCombobox*Listbox.selectForeground", C["text"])

    s.configure(".", background=C["bg"], foreground=C["text"], font=f.base, bordercolor=C["border"],
                lightcolor=C["border"], darkcolor=C["border"], focuscolor=C["primary"],
                troughcolor=C["heading"], selectbackground=C["select"], selectforeground=C["text"])
    s.configure("TFrame", background=C["bg"])
    s.configure("Card.TFrame", background=C["card"], bordercolor=C["border"], lightcolor=C["border"],
                darkcolor=C["border"], borderwidth=1, relief="solid")
    s.configure("Flat.TFrame", background=C["card"])
    s.configure("TLabel", background=C["bg"], foreground=C["text"])
    s.configure("Card.TLabel", background=C["card"])
    s.configure("Muted.TLabel", foreground=C["muted"], font=f.small)
    s.configure("CardMuted.TLabel", background=C["card"], foreground=C["muted"], font=f.small)
    s.configure("H2.TLabel", font=f.heading)
    s.configure("CardH2.TLabel", background=C["card"], font=f.heading)
    s.configure("TLabelframe", background=C["bg"], bordercolor=C["border"], lightcolor=C["border"],
                darkcolor=C["border"])
    s.configure("TLabelframe.Label", background=C["bg"], foreground=C["text"], font=f.bold)

    # ---- buttons: flat, generous padding, clear hover / pressed / disabled states ----
    def button(style: str, bg: str, fg: str, hover: str, pressed: str, border: str,
               padding=(14, 7), font=None) -> None:
        s.configure(style, width=0, padding=padding, background=bg, foreground=fg, bordercolor=border,
                    lightcolor=bg, darkcolor=bg, borderwidth=1, relief="flat", focusthickness=1,
                    focuscolor=C["primary"], font=font or f.base)
        s.map(style,
              background=[("disabled", C["bg"]), ("pressed", pressed), ("active", hover)],
              foreground=[("disabled", C["disabled_fg"])],
              bordercolor=[("disabled", C["border"]), ("focus", C["primary"])],
              lightcolor=[("disabled", C["bg"]), ("pressed", pressed), ("active", hover)],
              darkcolor=[("disabled", C["bg"]), ("pressed", pressed), ("active", hover)])

    button("TButton", C["surface"], C["text"], C["surface_hover"], C["border"], C["border"])
    button("Tool.TButton", C["surface"], C["text"], C["surface_hover"], C["border"], C["border"], padding=(10, 5))
    button("Ghost.TButton", C["bg"], C["muted"], C["surface"], C["surface_hover"], C["bg"], padding=(10, 5))
    button("Primary.TButton", C["primary"], C["on_primary"], C["primary_dark"], C["primary_dark"],
           C["primary"], padding=(20, 9), font=f.bold)
    s.map("Primary.TButton",
          background=[("disabled", C["primary_light"]), ("pressed", C["primary_dark"]), ("active", C["primary_dark"])],
          foreground=[("disabled", C["muted"])],
          bordercolor=[("disabled", C["primary_light"])],
          lightcolor=[("disabled", C["primary_light"]), ("active", C["primary_dark"])],
          darkcolor=[("disabled", C["primary_light"]), ("active", C["primary_dark"])])
    button("Danger.TButton", C["err_bg"], C["err"], C["err_hover"], C["err_hover"], C["err_bg"], padding=(10, 5))

    # ---- inputs ----
    entry_map = dict(bordercolor=[("focus", C["primary"])], lightcolor=[("focus", C["primary"])],
                     darkcolor=[("focus", C["primary"])])
    s.configure("TEntry", fieldbackground=C["card"], foreground=C["text"], padding=6, bordercolor=C["border"],
                lightcolor=C["border"], darkcolor=C["border"], insertcolor=C["text"])
    s.map("TEntry", **entry_map, fieldbackground=[("disabled", C["bg"])], foreground=[("disabled", C["disabled_fg"])])
    s.configure("TCombobox", fieldbackground=C["card"], foreground=C["text"], background=C["surface"],
                padding=6, arrowsize=14, arrowcolor=C["muted"], bordercolor=C["border"],
                lightcolor=C["border"], darkcolor=C["border"], insertcolor=C["text"])
    s.map("TCombobox", **entry_map, fieldbackground=[("readonly", C["card"]), ("disabled", C["bg"])],
          foreground=[("disabled", C["disabled_fg"])], arrowcolor=[("active", C["text"])])
    for name in ("TCheckbutton", "TRadiobutton"):
        s.configure(name, background=C["bg"], foreground=C["text"], indicatorbackground=C["card"],
                    indicatorforeground=C["on_primary"], indicatorcolor=C["card"], upperbordercolor=C["border"],
                    lowerbordercolor=C["border"], focuscolor=C["bg"])
        s.map(name, background=[("active", C["bg"])], foreground=[("disabled", C["disabled_fg"])],
              indicatorcolor=[("selected", C["primary"]), ("pressed", C["primary_light"])],
              upperbordercolor=[("selected", C["primary"])], lowerbordercolor=[("selected", C["primary"])])
    s.configure("TMenubutton", padding=(10, 5), background=C["surface"], foreground=C["text"],
                arrowcolor=C["muted"], bordercolor=C["border"], lightcolor=C["surface"], darkcolor=C["surface"])
    s.map("TMenubutton", background=[("active", C["surface_hover"])], foreground=[("disabled", C["disabled_fg"])])
    s.configure("TScrollbar", arrowsize=13, background=C["surface_hover"], troughcolor=C["bg"],
                bordercolor=C["bg"], lightcolor=C["surface_hover"], darkcolor=C["surface_hover"],
                arrowcolor=C["muted"], gripcount=0)
    s.map("TScrollbar", background=[("active", C["disabled_fg"])])
    s.configure("TPanedwindow", background=C["bg"])
    s.configure("Sash", sashthickness=8, background=C["bg"])
    s.configure("TSeparator", background=C["border"])

    # ---- notebook: the tab strip is hidden; the app draws its own step indicator instead ----
    s.configure("TNotebook", background=C["bg"], borderwidth=0, tabmargins=(0, 4, 0, 0))
    s.configure("TNotebook.Tab", padding=(18, 8), background=C["surface"], foreground=C["muted"], font=f.bold)
    s.map("TNotebook.Tab",
          background=[("selected", C["card"]), ("disabled", C["bg"])],
          foreground=[("selected", C["accent"]), ("disabled", C["disabled_fg"])])
    s.layout("Flat.TNotebook.Tab", [])
    s.configure("Flat.TNotebook", background=C["bg"], bordercolor=C["bg"], lightcolor=C["bg"],
                darkcolor=C["bg"], borderwidth=0, tabmargins=0, padding=0)

    # ---- tables ----
    s.configure("Treeview", background=C["card"], fieldbackground=C["card"], foreground=C["text"],
                rowheight=int(f.base.metrics("linespace") * 1.8), font=f.base, borderwidth=1,
                bordercolor=C["border"], lightcolor=C["card"], darkcolor=C["card"])
    s.configure("Treeview.Heading", background=C["heading"], foreground=C["muted"], font=f.small_bold,
                padding=(8, 8), relief="flat", borderwidth=0, bordercolor=C["border"],
                lightcolor=C["heading"], darkcolor=C["heading"])
    s.map("Treeview", background=[("selected", C["select"])] + _fixed_map(s, "background"),
          foreground=[("selected", C["text"])] + _fixed_map(s, "foreground"))
    s.map("Treeview.Heading", background=[("active", C["surface_hover"])])
    return f


# --------------------------------------------------------------------------------------
# Switching palette at run time
# --------------------------------------------------------------------------------------
_TK_COLOR_OPTIONS = ("background", "foreground", "highlightbackground", "highlightcolor", "activebackground",
                     "activeforeground", "selectbackground", "selectforeground", "insertbackground",
                     "disabledforeground")


def retheme_widgets(root: tk.Misc, old: Dict[str, str], new: Dict[str, str]) -> None:
    """Re-colour every classic ``tk`` widget under `root` from the `old` palette to the `new` one.

    ttk widgets are restyled by :func:`apply_theme`; this handles the ``tk.Frame`` / ``tk.Label`` /
    ``tk.Text`` / ``tk.Toplevel`` widgets (and ``Text`` tags) that were given explicit colours.
    Only colours that belong to the old palette are touched, so anything else is left alone.
    """
    lookup: Dict[str, str] = {}
    for key, value in old.items():
        lookup.setdefault(value.lower(), new[key])

    def convert(value) -> Optional[str]:
        new_value = lookup.get(str(value).lower())
        return new_value if new_value and new_value.lower() != str(value).lower() else None

    def walk(w: tk.Misc) -> None:
        if not isinstance(w, (ttk.Widget, tk.Menu)):
            for opt in _TK_COLOR_OPTIONS:
                try:
                    cur = w.cget(opt)           # type: ignore[attr-defined]
                except (tk.TclError, AttributeError):
                    continue
                nv = convert(cur)
                if nv:
                    try:
                        w.configure(**{opt: nv})    # type: ignore[attr-defined]
                    except tk.TclError:
                        pass
            if isinstance(w, tk.Text):
                for tag in w.tag_names():
                    for opt in ("foreground", "background"):
                        try:
                            nv = convert(w.tag_cget(tag, opt))
                        except tk.TclError:
                            continue
                        if nv:
                            w.tag_configure(tag, **{opt: nv})
        for child in w.winfo_children():
            walk(child)

    walk(root)
