"""RTL-safe editors for Arabic text.

Why this exists: Tk 8.6 Entry/Text widgets do not implement bidirectional editing. Windows draws
Arabic correctly (shaped and right-to-left), but the caret, mouse selection, double-click word
selection and Home/End are laid out left-to-right, so they land in the wrong place.

These dialogs avoid caret work completely:
  * NameEditor  - the name is split into WORDS, one small box per word. Clicking or tabbing into a
                  box selects the whole word, so you just retype it. Buttons add / remove / move
                  words. A Label (which Windows renders correctly) shows the real result live.
  * AskText     - a one-line prompt with the same live preview (used by Find & replace).
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import List, Optional

from .theme import COLORS, Fonts

PER_ROW = 4          # words per row; the first word sits at the RIGHT (Arabic reading order)
_WRAP = 640


def _clean(parts) -> str:
    return " ".join(" ".join(parts).split())


def _place_over(win: tk.Toplevel, parent) -> None:
    win.update_idletasks()
    try:
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - win.winfo_width()) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - win.winfo_height()) // 3)
        win.geometry(f"+{x}+{y}")
    except tk.TclError:
        pass


def _make_modal(win: tk.Toplevel, parent) -> None:
    _place_over(win, parent)
    win.deiconify()
    try:
        win.wait_visibility()
        win.grab_set()
    except tk.TclError:
        pass
    win.focus_force()


class NameEditor(tk.Toplevel):
    """Edit one name word by word. Read the answer from .result (None = cancelled)."""

    def __init__(self, parent, name: str, fonts: Fonts, title: str = "Edit name"):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.configure(background=COLORS["bg"])
        self.transient(parent)
        self.result: Optional[str] = None
        self._original = name
        self._big = (fonts.family, 14)
        self._huge = (fonts.family, 17)
        self._vars: List[tk.StringVar] = [self._new_var(w) for w in name.split()] or [self._new_var("")]
        self._entries: List[tk.Entry] = []
        self._focus = 0
        self._build()
        self._rebuild(0)
        self.bind("<Escape>", lambda _e: self._cancel())
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        _make_modal(self, parent)

    # ---- construction -------------------------------------------------
    def _new_var(self, text: str) -> tk.StringVar:
        var = tk.StringVar(master=self, value=text)
        var.trace_add("write", self._update_preview)
        return var

    def _build(self):
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)

        ttk.Label(body, text="How the name looks", style="Muted.TLabel").pack(anchor="w")
        self.preview = tk.Label(body, text="", font=self._huge, bg=COLORS["card"], fg=COLORS["text"],
                                anchor="e", justify="right", padx=14, pady=12, relief="solid", bd=1,
                                wraplength=_WRAP)
        self.preview.pack(fill="x", pady=(3, 12))

        ttk.Label(body, style="Muted.TLabel", wraplength=_WRAP, justify="left",
                  text="Words — click a word and retype it (it is selected for you), or press Tab for the next "
                       "word. The first word is on the right.").pack(anchor="w")
        self.words = tk.Frame(body, bg=COLORS["bg"])
        self.words.pack(fill="x", pady=8)

        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=(0, 12))
        for text, cmd, tip in (
            ("+ Add word after", self._add_word, "Insert an empty word after the current one"),
            ("Remove word", self._remove_word, "Delete the current word"),
            ("→ Move right", lambda: self._move(-1), "Move the current word one place to the right (earlier)"),
            ("← Move left", lambda: self._move(1), "Move the current word one place to the left (later)"),
        ):
            ttk.Button(bar, text=text, style="Tool.TButton", command=cmd).pack(side="left", padx=(0, 6))

        ttk.Label(body, text="Or replace the whole name — paste or type it here, then press Use:",
                  style="Muted.TLabel").pack(anchor="w")
        row = ttk.Frame(body)
        row.pack(fill="x", pady=4)
        self.full = tk.StringVar(master=self)
        fe = tk.Entry(row, textvariable=self.full, justify="right", font=self._big, relief="flat", bd=0, highlightthickness=1, highlightbackground=COLORS["border"], highlightcolor=COLORS["primary"],
                     bg=COLORS["card"], fg=COLORS["text"], insertbackground=COLORS["text"])
        fe.pack(side="left", fill="x", expand=True)
        fe.bind("<Return>", lambda _e: (self._use_full(), "break")[1])
        ttk.Button(row, text="Use", command=self._use_full).pack(side="left", padx=(8, 0))

        foot = ttk.Frame(body)
        foot.pack(fill="x", pady=(14, 0))
        ttk.Button(foot, text="Save  (Enter)", style="Primary.TButton", command=self._save).pack(side="right")
        ttk.Button(foot, text="Cancel  (Esc)", command=self._cancel).pack(side="right", padx=8)

    def _rebuild(self, focus: Optional[int]):
        for w in self.words.winfo_children():
            w.destroy()
        self._entries = []
        for i, var in enumerate(self._vars):
            e = tk.Entry(self.words, textvariable=var, width=13, justify="center", font=self._big,
                         relief="flat", bd=0, highlightthickness=2, highlightcolor=COLORS["primary"],
                         highlightbackground=COLORS["border"], bg=COLORS["card"], fg=COLORS["text"], insertbackground=COLORS["text"])
            e.grid(row=i // PER_ROW, column=PER_ROW - 1 - (i % PER_ROW), padx=4, pady=4)
            e.bind("<FocusIn>", lambda _ev, k=i: self._on_focus(k))
            e.bind("<Return>", lambda _ev: (self._save(), "break")[1])
            self._entries.append(e)
        self._update_preview()
        if focus is not None and self._entries:
            self._entries[max(0, min(focus, len(self._entries) - 1))].focus_set()

    # ---- behaviour ----------------------------------------------------------
    def _update_preview(self, *_):
        text = _clean(v.get() for v in self._vars)
        self.preview.configure(text=text if text else "(empty)")

    def _on_focus(self, k: int):
        self._focus = k
        self.after_idle(lambda: self._select_all(k))

    def _select_all(self, k: int):
        try:
            if 0 <= k < len(self._entries):
                self._entries[k].select_range(0, "end")
        except tk.TclError:
            pass

    def _add_word(self):
        at = min(self._focus + 1, len(self._vars))
        self._vars.insert(at, self._new_var(""))
        self._rebuild(at)

    def _remove_word(self):
        if len(self._vars) <= 1:
            self._vars[0].set("")
            self._rebuild(0)
            return
        del self._vars[self._focus]
        self._rebuild(min(self._focus, len(self._vars) - 1))

    def _move(self, delta: int):
        j = self._focus + delta
        if not (0 <= j < len(self._vars)):
            return
        self._vars[self._focus], self._vars[j] = self._vars[j], self._vars[self._focus]
        self._rebuild(j)

    def _use_full(self):
        words = self.full.get().split()
        if not words:
            return
        self._vars = [self._new_var(w) for w in words]
        self.full.set("")
        self._rebuild(0)

    def _save(self):
        new = _clean(v.get() for v in self._vars)
        # Keep the original text byte-for-byte when only spacing differs (names are never altered silently).
        self.result = self._original if new == _clean([self._original]) else new
        self._close()

    def _cancel(self):
        self.result = None
        self._close()

    def _close(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


class AskText(tk.Toplevel):
    """One-line text prompt with a live, correctly shaped preview. .result is None when cancelled."""

    def __init__(self, parent, title: str, prompt: str, fonts: Fonts, initial: str = ""):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.configure(background=COLORS["bg"])
        self.transient(parent)
        self.result: Optional[str] = None
        big = (fonts.family, 14)

        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=prompt, wraplength=_WRAP, justify="left").pack(anchor="w")
        self.var = tk.StringVar(master=self, value=initial)
        entry = tk.Entry(body, textvariable=self.var, justify="right", font=big, relief="flat", bd=0, highlightthickness=1, highlightbackground=COLORS["border"], highlightcolor=COLORS["primary"],
                         bg=COLORS["card"], fg=COLORS["text"], insertbackground=COLORS["text"], width=46)
        entry.pack(fill="x", pady=(8, 4))
        ttk.Label(body, text="How it looks", style="Muted.TLabel").pack(anchor="w", pady=(6, 0))
        self.preview = tk.Label(body, text="", font=(fonts.family, 16), bg=COLORS["card"], fg=COLORS["text"],
                                anchor="e", justify="right", padx=12, pady=8, relief="solid", bd=1,
                                wraplength=_WRAP)
        self.preview.pack(fill="x", pady=(3, 6))
        ttk.Label(body, style="Muted.TLabel", wraplength=_WRAP, justify="left",
                  text="Tip: Ctrl+A selects everything, then just type or paste. The caret can look misplaced "
                       "with Arabic; the preview above always shows the real text.").pack(anchor="w")
        foot = ttk.Frame(body)
        foot.pack(fill="x", pady=(12, 0))
        ttk.Button(foot, text="OK  (Enter)", style="Primary.TButton", command=self._ok).pack(side="right")
        ttk.Button(foot, text="Cancel  (Esc)", command=self._cancel).pack(side="right", padx=8)
        ttk.Button(foot, text="Clear", command=lambda: self.var.set("")).pack(side="left")

        self.var.trace_add("write", self._update)
        self._update()
        entry.bind("<Return>", lambda _e: (self._ok(), "break")[1])
        self.bind("<Escape>", lambda _e: self._cancel())
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        _make_modal(self, parent)
        entry.focus_set()
        entry.select_range(0, "end")

    def _update(self, *_):
        self.preview.configure(text=self.var.get() or "(empty)")

    def _ok(self):
        self.result = self.var.get()
        self._close()

    def _cancel(self):
        self.result = None
        self._close()

    def _close(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


def edit_name(parent, name: str, fonts: Fonts, title: str = "Edit name") -> Optional[str]:
    """Open the word-by-word editor. Returns the new name, or None if cancelled."""
    dlg = NameEditor(parent, name, fonts, title)
    dlg.wait_window()
    return dlg.result


def ask_text(parent, title: str, prompt: str, fonts: Fonts, initial: str = "") -> Optional[str]:
    """Open the text prompt. Returns the text ("" is allowed), or None if cancelled."""
    dlg = AskText(parent, title, prompt, fonts, initial)
    dlg.wait_window()
    return dlg.result
