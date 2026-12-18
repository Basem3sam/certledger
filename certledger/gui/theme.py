"""Colours, fonts and ttk styles (one place, so the whole app looks consistent)."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

COLORS = {
    "bg": "#F1F5F9",
    "card": "#FFFFFF",
    "header_bg": "#0F3D3A",
    "header_fg": "#E6FFFB",
    "header_muted": "#9CC9C4",
    "primary": "#0F766E",
    "primary_dark": "#115E59",
    "primary_light": "#CCFBF1",
    "text": "#0F172A",
    "muted": "#64748B",
    "border": "#CBD5E1",
    "err": "#B91C1C",
    "err_bg": "#FEE2E2",
    "warn": "#B45309",
    "warn_bg": "#FEF3C7",
    "info": "#1D4ED8",
    "info_bg": "#DBEAFE",
    "ok": "#15803D",
    "ok_bg": "#DCFCE7",
    "select": "#B6EDE6",
    "heading": "#E2E8F0",
}

# Fonts that can show Arabic come first for the data font.
_UI_FONTS = ("Segoe UI", "Tahoma", "SF Pro Text", "Helvetica Neue", "Noto Sans", "DejaVu Sans", "Arial")
_MONO_FONTS = ("Consolas", "Cascadia Mono", "Menlo", "DejaVu Sans Mono", "Liberation Mono", "Courier New")


class Fonts:
    """The fonts used by the app. `family` is a font that can show Arabic."""

    def __init__(self, root: tk.Misc) -> None:
        have = set(tkfont.families(root))
        self.family = next((f for f in _UI_FONTS if f in have), "TkDefaultFont")
        self.mono_family = next((f for f in _MONO_FONTS if f in have), "TkFixedFont")
        mk = lambda **kw: tkfont.Font(root=root, family=self.family, **kw)   # noqa: E731
        self.base = mk(size=11)
        self.small = mk(size=10)
        self.bold = mk(size=11, weight="bold")
        self.heading = mk(size=13, weight="bold")
        self.title = mk(size=20, weight="bold")
        self.mono = tkfont.Font(root=root, family=self.mono_family, size=11)


def _fixed_map(style: ttk.Style, option: str):
    """Work around the Tk 8.6.9 Treeview bug that ignores row tag colours."""
    return [e for e in style.map("Treeview", query_opt=option) if e[:2] != ("!disabled", "!selected")]


def apply_theme(root: tk.Misc) -> Fonts:
    """Create the fonts and ttk styles for the whole app. Returns the fonts."""
    C = COLORS
    f = Fonts(root)
    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    root.configure(background=C["bg"])
    root.option_add("*Font", f.base)
    root.option_add("*TCombobox*Listbox.font", f.base)

    s.configure(".", background=C["bg"], foreground=C["text"], font=f.base,
                bordercolor=C["border"], focuscolor=C["primary"], troughcolor=C["heading"])
    s.configure("TFrame", background=C["bg"])
    s.configure("Card.TFrame", background=C["card"])
    s.configure("TLabel", background=C["bg"], foreground=C["text"])
    s.configure("Card.TLabel", background=C["card"])
    s.configure("Muted.TLabel", foreground=C["muted"], font=f.small)
    s.configure("CardMuted.TLabel", background=C["card"], foreground=C["muted"], font=f.small)
    s.configure("H2.TLabel", font=f.heading)
    s.configure("CardH2.TLabel", background=C["card"], font=f.heading)
    s.configure("TLabelframe", background=C["bg"], bordercolor=C["border"])
    s.configure("TLabelframe.Label", background=C["bg"], foreground=C["text"], font=f.bold)

    s.configure("TButton", width=0, padding=(12, 6), background="#E2E8F0", foreground=C["text"],
                borderwidth=1, relief="flat", focusthickness=1)
    s.map("TButton", background=[("disabled", "#F1F5F9"), ("pressed", "#CBD5E1"), ("active", "#D5DEE9")],
          foreground=[("disabled", "#94A3B8")])
    s.configure("Primary.TButton", background=C["primary"], foreground="#FFFFFF", font=f.bold,
                padding=(18, 8), borderwidth=0)
    s.map("Primary.TButton",
          background=[("disabled", "#9CCBC6"), ("pressed", C["primary_dark"]), ("active", C["primary_dark"])],
          foreground=[("disabled", "#F0FDFA")])
    s.configure("Danger.TButton", background=C["err_bg"], foreground=C["err"], padding=(9, 4))
    s.map("Danger.TButton", background=[("disabled", "#F1F5F9"), ("active", "#FECACA")],
          foreground=[("disabled", "#94A3B8")])
    s.configure("Tool.TButton", padding=(9, 4))

    s.configure("TEntry", fieldbackground="#FFFFFF", padding=5, bordercolor=C["border"])
    s.map("TEntry", bordercolor=[("focus", C["primary"])])
    s.configure("TCombobox", fieldbackground="#FFFFFF", padding=5, arrowsize=14)
    s.configure("TCheckbutton", background=C["bg"])
    s.configure("TRadiobutton", background=C["bg"])
    s.configure("TMenubutton", padding=(9, 4), background="#E2E8F0")
    s.configure("TScrollbar", arrowsize=13, background="#E2E8F0", bordercolor=C["border"])
    s.configure("TPanedwindow", background=C["bg"])
    s.configure("Sash", sashthickness=8)

    s.configure("TNotebook", background=C["bg"], borderwidth=0, tabmargins=(0, 4, 0, 0))
    s.configure("TNotebook.Tab", padding=(18, 8), background="#E2E8F0", foreground=C["muted"], font=f.bold)
    s.map("TNotebook.Tab",
          background=[("selected", C["card"]), ("disabled", "#EEF2F6")],
          foreground=[("selected", C["primary_dark"]), ("disabled", "#A8B3C2")])

    s.configure("Treeview", background="#FFFFFF", fieldbackground="#FFFFFF", foreground=C["text"],
                rowheight=int(f.base.metrics("linespace") * 1.7), font=f.base, borderwidth=1,
                bordercolor=C["border"])
    s.configure("Treeview.Heading", background=C["heading"], foreground=C["text"], font=f.bold,
                padding=(6, 7), relief="flat")
    s.map("Treeview", background=[("selected", C["select"])] + _fixed_map(s, "background"),
          foreground=[("selected", C["text"])] + _fixed_map(s, "foreground"))
    s.map("Treeview.Heading", background=[("active", "#D5DEE9")])
    return f
