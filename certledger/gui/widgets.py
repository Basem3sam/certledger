"""Small reusable widgets: tooltips, info banners, stat tiles, tables, drag & drop, inline cell editor."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional, Sequence, Tuple

from .theme import COLORS, get_fonts

# (id, heading, width, anchor, stretch)
Column = Tuple[str, str, int, str, bool]


class ToolTip:
    """A small help bubble that appears when the mouse rests on a widget."""

    def __init__(self, widget: tk.Misc, text: str, delay: int = 450) -> None:
        self.widget, self.text, self.delay = widget, text, delay
        self._job: Optional[str] = None
        self._win: Optional[tk.Toplevel] = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _schedule(self, _e=None) -> None:
        self._cancel()
        self._job = self.widget.after(self.delay, self._show)

    def _cancel(self) -> None:
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def _show(self) -> None:
        self._job = None
        if self._win is not None or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            win = tk.Toplevel(self.widget)
        except tk.TclError:
            return
        win.wm_overrideredirect(True)
        win.wm_geometry(f"+{x}+{y}")
        win.configure(background=COLORS["border"])
        fonts = get_fonts()
        kw = {"font": fonts.small} if fonts else {}
        tk.Label(win, text=self.text, justify="left", wraplength=340, bg=COLORS["tooltip_bg"],
                 fg=COLORS["tooltip_fg"], padx=10, pady=6, **kw).pack(padx=1, pady=1)
        self._win = win

    def _hide(self, _e=None) -> None:
        self._cancel()
        if self._win is not None:
            try:
                self._win.destroy()
            except tk.TclError:
                pass
            self._win = None


class InfoBanner(tk.Frame):
    """A dismissible explanation box shown at the top of a step. Place it with .grid(), then hide()/show()."""

    def __init__(self, parent, title: str, text: str, on_close: Optional[Callable[[], None]] = None) -> None:
        super().__init__(parent, bg=COLORS["info_bg"], highlightthickness=1, highlightbackground=COLORS["info_border"])
        fonts = get_fonts()
        title_font = fonts.bold if fonts else ("TkDefaultFont", 10, "bold")
        body_font = fonts.base if fonts else "TkDefaultFont"
        self._on_close = on_close
        body = tk.Frame(self, bg=COLORS["info_bg"])
        body.pack(side="left", fill="both", expand=True, padx=(14, 4), pady=10)
        tk.Label(body, text="ⓘ  " + title, anchor="w", bg=COLORS["info_bg"], fg=COLORS["info"],
                 font=title_font).pack(fill="x")
        self._msg = tk.Label(body, text=text, anchor="w", justify="left", bg=COLORS["info_bg"],
                             fg=COLORS["text"], wraplength=900, font=body_font)
        self._msg.pack(fill="x", pady=(2, 0))
        close = tk.Label(self, text="✕", bg=COLORS["info_bg"], fg=COLORS["muted"], cursor="hand2", padx=12)
        close.pack(side="right", anchor="n", pady=6)
        close.bind("<Button-1>", lambda _e: self.close())
        ToolTip(close, "Hide this tip (Help ▸ Show tips again brings it back)")
        self.bind("<Configure>", lambda e: self._msg.configure(wraplength=max(200, e.width - 70)))

    def close(self) -> None:
        self.hide()
        if self._on_close:
            self._on_close()

    def hide(self) -> None:
        self.grid_remove()

    def show(self) -> None:
        self.grid()


class StatTile(ttk.Frame):
    """A small card with a big value (bound to a StringVar) and a caption."""

    def __init__(self, parent, title: str, var: tk.StringVar) -> None:
        super().__init__(parent, style="Card.TFrame", padding=(14, 10))
        fonts = get_fonts()
        ttk.Label(self, text=title, style="CardMuted.TLabel").pack(anchor="w")
        tk.Label(self, textvariable=var, bg=COLORS["card"], fg=COLORS["accent"],
                 font=fonts.stat if fonts else ("TkDefaultFont", 18, "bold")).pack(anchor="w", pady=(2, 0))


class Stepper(tk.Frame):
    """Clickable step indicator for the wizard:  (1) Files ── (2) Certificates ── (3) Checks ── (4) Append.

    `steps` are (tab_index, label) pairs; `extra` is one more (tab_index, label) shown at the right
    edge without a number (the master-data viewer). The widget only draws: the caller says which tab is
    current and which tabs are enabled through :meth:`set_state`, and gets `on_select(tab_index)` clicks.
    """
    BADGE = 30

    def __init__(self, parent, steps: Sequence[Tuple[int, str]], on_select: Callable[[int], None],
                 extra: Optional[Tuple[int, str]] = None) -> None:
        super().__init__(parent, bg=COLORS["header_bg"])
        self._steps = list(steps)
        self._extra = extra
        self._on_select = on_select
        self._current = steps[0][0] if steps else 0
        self._enabled = {idx: True for idx, _ in self._steps}
        if extra:
            self._enabled[extra[0]] = True
        self._badges: dict = {}
        self._labels: dict = {}
        self._lines: list = []
        fonts = get_fonts()
        self._font = fonts.bold if fonts else ("TkDefaultFont", 10, "bold")
        self._font_plain = fonts.base if fonts else "TkDefaultFont"
        for pos, (idx, label) in enumerate(self._steps):
            if pos:
                line = tk.Frame(self, height=2, width=44)
                line.pack(side="left", pady=(0, 2), padx=6)
                self._lines.append(line)
            cell = tk.Frame(self, bg=COLORS["header_bg"], padx=2, pady=10)
            cell.pack(side="left")
            badge = tk.Canvas(cell, width=self.BADGE, height=self.BADGE, highlightthickness=0, bd=0)
            badge.pack(side="left")
            text = tk.Label(cell, text=label, padx=8)
            text.pack(side="left")
            self._badges[idx], self._labels[idx] = badge, text
            for w in (cell, badge, text):
                w.bind("<Button-1>", lambda _e, i=idx: self._click(i))
        if extra:
            idx, label = extra
            text = tk.Label(self, text="▦  " + label, padx=10, pady=10)
            text.pack(side="right")
            text.bind("<Button-1>", lambda _e, i=idx: self._click(i))
            self._labels[idx] = text
        self.redraw()

    def set_state(self, current: int, enabled: dict) -> None:
        """`current`: the selected tab index. `enabled`: {tab_index: True/False}."""
        self._current = current
        self._enabled.update(enabled)
        self.redraw()

    def _click(self, idx: int) -> None:
        if self._enabled.get(idx, False):
            self._on_select(idx)

    def _kind(self, idx: int) -> str:
        if idx == self._current:
            return "current"
        if not self._enabled.get(idx, False):
            return "disabled"
        order = [i for i, _ in self._steps]
        if idx in order and self._current in order and order.index(idx) < order.index(self._current):
            return "done"
        return "ready"

    def redraw(self) -> None:
        C = COLORS
        self.configure(bg=C["header_bg"])
        for pos, (idx, _label) in enumerate(self._steps):
            kind = self._kind(idx)
            cv, lbl = self._badges[idx], self._labels[idx]
            cell_bg = C["header_bg"]
            cv.master.configure(bg=cell_bg)
            cv.configure(bg=cell_bg)
            cv.delete("all")
            b = self.BADGE
            if kind == "current":
                fill, outline, fg, mark = C["primary"], C["primary"], C["on_primary"], str(pos + 1)
            elif kind == "done":
                fill, outline, fg, mark = C["primary_light"], C["primary_light"], C["accent"], "✓"
            elif kind == "ready":
                fill, outline, fg, mark = cell_bg, C["border"], C["muted"], str(pos + 1)
            else:
                fill, outline, fg, mark = cell_bg, C["border"], C["disabled_fg"], str(pos + 1)
            cv.create_oval(2, 2, b - 2, b - 2, fill=fill, outline=outline, width=1.5)
            cv.create_text(b / 2, b / 2, text=mark, fill=fg, font=self._font)
            text_fg = {"current": C["text"], "done": C["text"], "ready": C["muted"], "disabled": C["disabled_fg"]}[kind]
            lbl.configure(bg=cell_bg, fg=text_fg, font=self._font if kind == "current" else self._font_plain)
            clickable = kind in ("current", "done", "ready")
            for w in (cv, lbl, cv.master):
                w.configure(cursor="hand2" if clickable else "")
        order = [i for i, _ in self._steps]
        cur_pos = order.index(self._current) if self._current in order else -1
        for pos, line in enumerate(self._lines):
            line.configure(bg=C["primary"] if pos < cur_pos else C["border"])
        if self._extra:
            idx = self._extra[0]
            lbl = self._labels[idx]
            if idx == self._current:
                fg, font = C["accent"], self._font
            elif self._enabled.get(idx, False):
                fg, font = C["muted"], self._font_plain
            else:
                fg, font = C["disabled_fg"], self._font_plain
            lbl.configure(bg=C["header_bg"], fg=fg, font=font,
                          cursor="hand2" if self._enabled.get(idx, False) else "")


def make_tree(parent, columns: Sequence[Column], height: int = 10,
              selectmode: str = "browse") -> Tuple[ttk.Frame, ttk.Treeview]:
    """A table with a vertical scrollbar. Returns (frame to place, the Treeview)."""
    frame = ttk.Frame(parent)
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height,
                        selectmode=selectmode)
    for cid, heading, width, anchor, stretch in columns:
        tree.heading(cid, text=heading, anchor="center")
        tree.column(cid, width=width, minwidth=min(width, 40), anchor=anchor, stretch=stretch)
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    sb.grid(row=0, column=1, sticky="ns")
    return frame, tree


def popup_menu(tree: ttk.Treeview, menu: tk.Menu, event) -> None:
    """Right-click menu: select the row under the pointer (if it is not selected yet), then show the menu."""
    item = tree.identify_row(event.y)
    if item and item not in tree.selection():
        tree.selection_set(item)
        tree.focus(item)
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()


class DragHelper:
    """Drag rows of a Treeview. On release, calls on_drop(items, event) with the dragged item ids.

    A plain click never counts as a drag. If the pressed row belongs to a multi-row selection,
    the whole selection is dragged.
    """
    THRESHOLD = 6

    def __init__(self, tree: ttk.Treeview, on_drop: Callable[[list, tk.Event], None]) -> None:
        self.tree, self.on_drop = tree, on_drop
        self._items: list = []
        self._start = (0, 0)
        self._dragging = False
        # Instance bindings run before the class bindings, so the selection is still the old one here.
        tree.bind("<ButtonPress-1>", self._press, add="+")
        tree.bind("<B1-Motion>", self._motion, add="+")
        tree.bind("<ButtonRelease-1>", self._release, add="+")

    def _press(self, e) -> None:
        self._dragging = False
        self._items = []
        if self.tree.identify_region(e.x, e.y) not in ("cell", "tree"):
            return
        item = self.tree.identify_row(e.y)
        if not item:
            return
        sel = list(self.tree.selection())
        self._items = sel if item in sel else [item]
        self._start = (e.x, e.y)

    def _motion(self, e) -> None:
        if not self._items:
            return
        if not self._dragging and (abs(e.x - self._start[0]) + abs(e.y - self._start[1])) >= self.THRESHOLD:
            self._dragging = True
            self.tree.configure(cursor="hand2")

    def _release(self, e) -> None:
        was, items = self._dragging, self._items
        self._dragging, self._items = False, []
        self.tree.configure(cursor="")
        if was and items:
            self.on_drop(items, e)


def edit_cell(tree: ttk.Treeview, item: str, column: str, initial: str,
              commit: Callable[[str, str, str], None]) -> Optional[ttk.Entry]:
    """Edit one cell in place. Enter (or clicking elsewhere) calls commit(item, column, text); Esc cancels."""
    tree.see(item)
    tree.update_idletasks()
    box = tree.bbox(item, column)
    if not box:
        return None
    x, y, w, h = box
    entry = ttk.Entry(tree, justify="center")
    entry.insert(0, initial)
    entry.select_range(0, "end")
    entry.place(x=x, y=y, width=w, height=h)
    entry.focus_set()
    state = {"done": False}

    def finish(save: bool) -> None:
        if state["done"]:
            return
        state["done"] = True
        value = entry.get()
        try:
            entry.destroy()
        except tk.TclError:
            pass
        tree.focus_set()
        if save and value != initial:
            commit(item, column, value)

    entry.bind("<Return>", lambda _e: (finish(True), "break")[1])
    entry.bind("<KP_Enter>", lambda _e: (finish(True), "break")[1])
    entry.bind("<Escape>", lambda _e: (finish(False), "break")[1])
    entry.bind("<FocusOut>", lambda _e: finish(True))
    return entry
