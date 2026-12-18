"""CertLedger desktop app (Tkinter).

A 4-step wizard (Files -> Certificates -> Checks -> Append) plus a read-only viewer of the
master workbook. All logic lives in certledger.workflow.Workflow; this module only draws
widgets and forwards the user's actions to it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tkinter as tk
from collections import Counter
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Dict, List, Optional

from .. import __version__
from ..config import HEADERS
from ..errors import CertLedgerError
from ..models import ERROR, INFO, WARNING, Issue
from ..settings import delete_draft, load_draft, load_settings, save_draft, save_settings
from ..textutil import normalize_name, to_western_digits
from ..workflow import Workflow
from . import texts
from .theme import COLORS, apply_theme, current_mode, retheme_widgets, set_mode
from .name_editor import ask_text, edit_name
from .widgets import DragHelper, InfoBanner, StatTile, Stepper, ToolTip, edit_cell, make_tree, popup_menu

TAB_FILES, TAB_CERTS, TAB_CHECKS, TAB_APPEND, TAB_MASTER = range(5)

_FAIL = object()
_SPLIT = re.compile(r"[\s,;\u060c]+")
_RE_GROUP = re.compile(r"certificate group (\d+)")
_RE_PAGE = re.compile(r"page-group (\d+)")
_RE_ROW = re.compile(r"staging row (\d+)")
_LATIN = re.compile(r"[A-Za-z]")

_SEV_LABEL = {ERROR: "● Error", WARNING: "● Warning", INFO: "● Note"}


def _fmt_pages(pages: List[int]) -> str:
    if not pages:
        return "by hand"
    out = []
    start = prev = pages[0]
    for p in pages[1:]:
        if p == prev + 1:
            prev = p
            continue
        out.append(str(start) if start == prev else f"{start}–{prev}")
        start = prev = p
    out.append(str(start) if start == prev else f"{start}–{prev}")
    return ", ".join(out)


def _open_path(path) -> bool:
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except Exception:
        return False


class App(ttk.Frame):
    def __init__(self, master, session=None, settings=None):
        super().__init__(master)
        self.root = self.winfo_toplevel()
        self.session = session or Workflow()
        self.settings = settings if settings is not None else load_settings()
        self.fonts = apply_theme(self.root, self.settings.get("theme", "light"))
        self.dark_var = tk.BooleanVar(value=current_mode() == "dark")

        self._banners: Dict[str, InfoBanner] = {}
        self._match: Optional[Dict[int, set]] = None      # active search: {group: {row positions}}
        self._shown_group: Optional[int] = None
        self._states: List[str] = []
        self._filter_job = None
        self._draft_job = None
        self._all_issues: List[Issue] = []
        self._shown_issues: Dict[str, Issue] = {}
        self._last_output: Optional[Path] = None
        self._batch_active = False

        s = self.settings
        self.staging_var = tk.StringVar(value=s.get("last_staging", ""))
        self.master_var = tk.StringVar(value=s.get("last_master", ""))
        self.cert_var = tk.StringVar()
        self.search_var = tk.StringVar()
        self.qa_name = tk.StringVar()
        self.qa_reg = tk.StringVar()
        self.rows_title = tk.StringVar(value="")
        self.summary_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Ready. Start by choosing your files.")
        self.draft_var = tk.StringVar(value="")
        self.mode_var = tk.StringVar(value="master")
        self.export_dir_var = tk.StringVar(value=s.get("export_dir", ""))
        self.export_where = tk.StringVar(value="")
        self.preview_var = tk.BooleanVar(value=True)
        self.master_search = tk.StringVar()
        self.master_count = tk.StringVar(value="")
        self.files_notice = tk.StringVar(value="")
        self.checks_info = tk.StringVar(value="")
        self.detail_title = tk.StringVar(value="Select a line above to see what it means.")
        self.detail_meaning = tk.StringVar(value="")
        self.detail_fix = tk.StringVar(value="")
        self.append_status_var = tk.StringVar(value="")
        self.sev_vars = {ERROR: tk.BooleanVar(value=True), WARNING: tk.BooleanVar(value=True),
                         INFO: tk.BooleanVar(value=True)}
        self.badge_vars = {ERROR: tk.StringVar(value="0 errors"), WARNING: tk.StringVar(value="0 warnings"),
                           INFO: tk.StringVar(value="0 notes")}
        self.tile_vars = {k: tk.StringVar(value="–") for k in
                          ("groups", "last_serial", "next_serial", "last_cert", "pages", "rows")}
        self.append_tiles = {k: tk.StringVar(value="–") for k in ("certs", "rows", "serials", "after")}

        self.pack(fill="both", expand=True)
        self._build_menu()
        self._build_header()
        self._build_status()
        self._build()
        self._bind_keys()
        self.search_var.trace_add("write", self._on_search_changed)
        self.master_search.trace_add("write", lambda *_: self._debounce_master())
        self.export_dir_var.trace_add("write", lambda *_: self._refresh_export_where())
        self._update_tab_states()

    # ===================================================================== layout
    def _header_button(self, parent, text, command, tip=""):
        """A small flat button for the header bar (hover highlight reads the live palette)."""
        lbl = tk.Label(parent, text=text, font=self.fonts.small_bold, bg=COLORS["header_bg"], fg=COLORS["muted"],
                       cursor="hand2", padx=12, pady=6, highlightthickness=1,
                       highlightbackground=COLORS["border"])
        lbl.bind("<Enter>", lambda _e: lbl.configure(bg=COLORS["surface"], fg=COLORS["text"]))
        lbl.bind("<Leave>", lambda _e: lbl.configure(bg=COLORS["header_bg"], fg=COLORS["muted"]))
        lbl.bind("<Button-1>", lambda _e: command())
        if tip:
            ToolTip(lbl, tip)
        return lbl

    def _build_header(self):
        C = COLORS
        bar = tk.Frame(self, bg=C["header_bg"])
        bar.pack(fill="x")
        inner = tk.Frame(bar, bg=C["header_bg"], padx=20, pady=12)
        inner.pack(fill="x")
        tk.Label(inner, text="C", font=self.fonts.title, bg=C["primary"], fg=C["on_primary"],
                 padx=9).pack(side="left")
        tk.Label(inner, text="CertLedger", font=self.fonts.title, bg=C["header_bg"],
                 fg=C["header_fg"]).pack(side="left", padx=(12, 0))
        tk.Label(inner, text=f"v{__version__}", font=self.fonts.small, bg=C["header_bg"],
                 fg=C["header_muted"]).pack(side="left", padx=(8, 0), pady=(8, 0))
        tk.Label(inner, text="Append confirmed certificates to the master workbook — safely.",
                 font=self.fonts.base, bg=C["header_bg"], fg=C["header_muted"]).pack(side="left", padx=24, pady=(6, 0))
        self._header_button(inner, "?  Help", self.show_guide, "Quick guide (F1)").pack(side="right")
        self.theme_btn = self._header_button(inner, "", self.toggle_theme, "Switch between light and dark (Ctrl+Shift+D)")
        self.theme_btn.pack(side="right", padx=(0, 8))
        self._update_theme_button()

        self.stepper = Stepper(
            bar, [(TAB_FILES, "Files"), (TAB_CERTS, "Certificates"), (TAB_CHECKS, "Checks"), (TAB_APPEND, "Append")],
            on_select=lambda i: self.nb.select(i), extra=(TAB_MASTER, "Master data"))
        self.stepper.pack(fill="x", padx=20)
        tk.Frame(bar, height=1, bg=C["border"]).pack(fill="x")

    def _build_status(self):
        C = COLORS
        bar = tk.Frame(self, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        bar.pack(side="bottom", fill="x")
        tk.Label(bar, textvariable=self.status_var, anchor="w", bg=C["card"], fg=C["text"],
                 padx=12, pady=6).pack(side="left", fill="x", expand=True)
        tk.Label(bar, textvariable=self.draft_var, bg=C["card"], fg=C["muted"], padx=12).pack(side="right")

    def _build(self):
        self.nb = ttk.Notebook(self, style="Flat.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=10, pady=(8, 4))
        self.tab_files = ttk.Frame(self.nb, padding=14)
        self.tab_certs = ttk.Frame(self.nb, padding=14)
        self.tab_checks = ttk.Frame(self.nb, padding=14)
        self.tab_append = ttk.Frame(self.nb, padding=14)
        self.tab_master = ttk.Frame(self.nb, padding=14)
        self.nb.add(self.tab_files, text="1 · Files")
        self.nb.add(self.tab_certs, text="2 · Certificates")
        self.nb.add(self.tab_checks, text="3 · Checks")
        self.nb.add(self.tab_append, text="4 · Append")
        self.nb.add(self.tab_master, text="Master data")
        self._build_files()
        self._build_certs()
        self._build_checks()
        self._build_append()
        self._build_master()
        self.nb.bind("<<NotebookTabChanged>>", self._on_tab_changed)

    def _build_menu(self):
        m = tk.Menu(self.root)
        self.root.configure(menu=m)

        fm = tk.Menu(m, tearoff=0)
        m.add_cascade(label="File", menu=fm)
        fm.add_command(label="Load files", accelerator="Ctrl+L", command=self.on_load)
        fm.add_separator()
        fm.add_command(label="Save draft as…", command=self.on_save_draft_as)
        fm.add_command(label="Open draft…", command=self.on_open_draft)
        fm.add_separator()
        fm.add_command(label="Exit", command=self.on_close)

        self.edit_menu = tk.Menu(m, tearoff=0, postcommand=self._update_edit_menu)
        m.add_cascade(label="Edit", menu=self.edit_menu)
        self.edit_menu.add_command(label="Undo", accelerator="Ctrl+Z", command=self.on_undo_edit)
        self.edit_menu.add_command(label="Redo", accelerator="Ctrl+Y", command=self.on_redo_edit)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="New certificate", accelerator="Ctrl+N", command=self.on_new_group)
        self.edit_menu.add_command(label="Find…", accelerator="Ctrl+F", command=self.focus_search)
        self.edit_menu.add_command(label="Find & replace in names…", command=self.on_replace)

        vm = tk.Menu(m, tearoff=0)
        m.add_cascade(label="View", menu=vm)
        vm.add_checkbutton(label="Dark mode", accelerator="Ctrl+Shift+D", variable=self.dark_var,
                           command=lambda: self.set_theme("dark" if self.dark_var.get() else "light"))

        hm = tk.Menu(m, tearoff=0)
        m.add_cascade(label="Help", menu=hm)
        hm.add_command(label="Quick guide", accelerator="F1", command=self.show_guide)
        hm.add_command(label="Keyboard shortcuts", command=self.show_shortcuts)
        hm.add_command(label="What do the checks mean?", command=self.show_check_glossary)
        hm.add_command(label="Show tips again", command=self.show_tips_again)
        hm.add_separator()
        hm.add_command(label="About CertLedger", command=self.show_about)

    def _update_edit_menu(self):
        s = self.session
        self.edit_menu.entryconfig(0, state="normal" if s.can_undo_edit else "disabled")
        self.edit_menu.entryconfig(1, state="normal" if s.can_redo_edit else "disabled")

    def _bind_keys(self):
        r = self.root
        r.bind_all("<Control-z>", lambda e: self._key(self.on_undo_edit))
        r.bind_all("<Control-y>", lambda e: self._key(self.on_redo_edit))
        r.bind_all("<Control-n>", lambda e: self._key(self.on_new_group))
        r.bind_all("<Control-f>", lambda e: self._key(self.focus_search))
        r.bind_all("<Control-l>", lambda e: self._key(self.on_load))
        r.bind_all("<F1>", lambda e: self._key(self.show_guide))
        for seq in ("<Control-Shift-D>", "<Control-Shift-d>"):
            r.bind_all(seq, lambda e: self._key(self.toggle_theme))
        r.bind_all("<F2>", lambda e: self._key(self._edit_selected_row))
        r.bind_all("<Delete>", lambda e: self._key(self._on_delete_key))
        r.bind_all("<Alt-Up>", lambda e: self._key(lambda: self._on_alt_move(-1)))
        r.bind_all("<Alt-Down>", lambda e: self._key(lambda: self._on_alt_move(1)))

    # ===================================================================== helpers
    def _key(self, fn):
        """Run a keyboard shortcut unless the user is typing in a text field."""
        try:
            w = self.focus_get()
        except KeyError:
            w = None
        if isinstance(w, (tk.Entry, tk.Text, ttk.Entry)):
            return None
        fn()
        return "break"

    # ===================================================================== theme
    def _update_theme_button(self):
        self.theme_btn.configure(text="☀  Light" if current_mode() == "dark" else "☾  Dark")

    def toggle_theme(self):
        self.set_theme("light" if current_mode() == "dark" else "dark")

    def set_theme(self, mode: str):
        """Switch between the light and the dark palette without rebuilding the window."""
        old = set_mode(mode)
        self.fonts = apply_theme(self.root)                   # restyle every ttk widget
        retheme_widgets(self.root, old, COLORS)               # recolour the classic tk widgets
        self._style_trees()
        self.stepper.redraw()
        self.dark_var.set(current_mode() == "dark")
        self._update_theme_button()
        self.settings["theme"] = current_mode()
        save_settings(self.settings)

    def _style_trees(self):
        """(Re)apply the row colours of every table from the active palette."""
        C = COLORS
        for tree in (self.group_tree, self.rows_tree):
            tree.tag_configure("bad", foreground=C["err"])
            tree.tag_configure("warn", foreground=C["warn"])
        self.issue_tree.tag_configure(ERROR, foreground=C["err"])
        self.issue_tree.tag_configure(WARNING, foreground=C["warn"])
        self.issue_tree.tag_configure(INFO, foreground=C["muted"])
        self.master_tree.tag_configure("hdr", foreground=C["muted"])
        self.master_tree.tag_configure("new", foreground=C["accent"])
        self.master_tree.tag_configure("marker", foreground=C["ok"])

    def _say(self, text: str):
        self.status_var.set(text)

    def _error(self, exc):
        messagebox.showerror("CertLedger", str(exc), parent=self.root)

    def _try(self, fn, *args, **kw):
        """Call fn; on an expected error show it and return _FAIL."""
        try:
            return fn(*args, **kw)
        except (CertLedgerError, ValueError) as exc:
            self._error(exc)
            return _FAIL

    @contextmanager
    def _busy(self, message: str):
        self._say(message)
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            yield
        finally:
            self.root.configure(cursor="")

    def _btn(self, parent, text, command, tip="", style="Tool.TButton", padx=2):
        b = ttk.Button(parent, text=text, command=command, style=style)
        b.pack(side="left", padx=padx)
        if tip:
            ToolTip(b, tip)
        return b

    def _banner(self, parent, key: str, row: int) -> InfoBanner:
        title, text = texts.TAB_HELP[key]
        b = InfoBanner(parent, title, text, on_close=lambda k=key: self._hide_tip(k))
        b.grid(row=row, column=0, sticky="ew")
        if key in set(self.settings.get("hidden_tips", [])):
            b.hide()
        self._banners[key] = b
        return b

    def _hide_tip(self, key: str):
        hidden = set(self.settings.get("hidden_tips", []))
        hidden.add(key)
        self.settings["hidden_tips"] = sorted(hidden)

    def show_tips_again(self):
        self.settings["hidden_tips"] = []
        for b in self._banners.values():
            b.show()

    def _center(self, win):
        win.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - win.winfo_width()) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - win.winfo_height()) // 3)
        win.geometry(f"+{x}+{y}")

    def _update_tab_states(self):
        has_info = self.session.info is not None
        for idx in (TAB_CERTS, TAB_CHECKS):
            self.nb.tab(idx, state="normal" if (has_info and self._batch_active) else "disabled")
        self.nb.tab(TAB_MASTER, state="normal" if has_info else "disabled")
        self._sync_stepper()

    def _sync_stepper(self):
        if not hasattr(self, "stepper") or not hasattr(self, "nb"):
            return
        try:
            current = self.nb.index(self.nb.select())
            enabled = {i: self.nb.tab(i, "state") != "disabled" for i in range(5)}
        except tk.TclError:
            return
        self.stepper.set_state(current, enabled)

    def _cur_group(self) -> Optional[int]:
        sel = self.group_tree.selection()
        return int(sel[0]) if sel else None

    def _sel_rows(self) -> List[int]:
        return sorted(int(i) for i in self.rows_tree.selection())

    def _no_filter(self) -> bool:
        if self._match is None:
            return True
        self._say("Clear the search first (the ✕ button) — reordering needs the full list.")
        return False

    # ===================================================================== step 1: files
    def _build_files(self):
        f = self.tab_files
        f.columnconfigure(0, weight=1)
        self._banner(f, "files", 0)

        card = ttk.Frame(f, style="Card.TFrame", padding=16)
        card.grid(row=1, column=0, sticky="ew", pady=(10, 8))
        card.columnconfigure(0, weight=1)

        ttk.Label(card, text="Staging file", style="CardH2.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(card, text="The 4-column workbook made from the scanned PDFs and confirmed by you. "
                             "Optional: you can also type certificates by hand.",
                  style="CardMuted.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.cb_staging = ttk.Combobox(card, textvariable=self.staging_var,
                                       values=self.settings.get("recent_staging", []))
        self.cb_staging.grid(row=2, column=0, sticky="ew", pady=(0, 14))
        ttk.Button(card, text="Browse…", command=self._browse_staging).grid(row=2, column=1, padx=(8, 0), pady=(0, 14))

        ttk.Label(card, text="Master workbook", style="CardH2.TLabel").grid(row=3, column=0, sticky="w")
        ttk.Label(card, text="The client's master file (e.g. 2026.xlsm). It is never changed until you press "
                             "Append in step 4, and a backup is made first.",
                  style="CardMuted.TLabel").grid(row=4, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.cb_master = ttk.Combobox(card, textvariable=self.master_var,
                                      values=self.settings.get("recent_master", []))
        self.cb_master.grid(row=5, column=0, sticky="ew", pady=(0, 14))
        ttk.Button(card, text="Browse…", command=self._browse_master).grid(row=5, column=1, padx=(8, 0), pady=(0, 14))

        bar = ttk.Frame(card, style="Card.TFrame")
        bar.grid(row=6, column=0, columnspan=2, sticky="w")
        b = ttk.Button(bar, text="Load files", style="Primary.TButton", command=self.on_load)
        b.pack(side="left")
        ToolTip(b, "Read both files. Nothing is changed.")
        b2 = ttk.Button(bar, text="Start without a staging file", command=self.on_load_manual)
        b2.pack(side="left", padx=10)
        ToolTip(b2, "Read only the master and type the certificates by hand.")

        tiles = ttk.Frame(f)
        tiles.grid(row=2, column=0, sticky="ew", pady=(4, 8))
        spec = [("groups", "Certificates in master"), ("last_serial", "Last serial"),
                ("next_serial", "Next serial"), ("last_cert", "Last certificate no."),
                ("pages", "Staging pages"), ("rows", "Rows in this batch")]
        for k, (key, title) in enumerate(spec):
            tiles.columnconfigure(k, weight=1, uniform="tiles")
            StatTile(tiles, title, self.tile_vars[key]).grid(row=0, column=k, sticky="ew", padx=(0 if k == 0 else 6, 0))

        tk.Label(f, textvariable=self.files_notice, anchor="w", bg=COLORS["bg"], fg=COLORS["ok"],
                 font=self.fonts.bold).grid(row=3, column=0, sticky="w", pady=(2, 6))

        safe = ttk.Frame(f, style="Card.TFrame", padding=14)
        safe.grid(row=4, column=0, sticky="ew")
        ttk.Label(safe, text="How CertLedger protects your master", style="CardH2.TLabel").pack(anchor="w")
        ttk.Label(
            safe, style="Card.TLabel", justify="left",
            text="•  Nothing is written until the checks show no errors.\n"
                 "•  A temporary copy is written and verified first (old rows unchanged, new rows exactly as planned, "
                 "macros still present).\n"
                 "•  A timestamped backup is kept in certledger_backups/ next to the master.\n"
                 "•  “Undo last append” restores that backup at any time.",
        ).pack(anchor="w", pady=(4, 0))

    def _browse_staging(self):
        start = str(Path(self.staging_var.get()).parent) if self.staging_var.get().strip() else None
        path = filedialog.askopenfilename(parent=self.root, title="Staging file", initialdir=start,
                                          filetypes=[("Excel", "*.xlsx *.xlsm"), ("All files", "*.*")])
        if path:
            self.staging_var.set(path)

    def _browse_master(self):
        start = str(Path(self.master_var.get()).parent) if self.master_var.get().strip() else None
        path = filedialog.askopenfilename(parent=self.root, title="Master file", initialdir=start,
                                          filetypes=[("Excel", "*.xlsm *.xlsx"), ("All files", "*.*")])
        if path:
            self.master_var.set(path)

    def on_load(self):
        self._load(use_staging=True)

    def on_load_manual(self):
        self._load(use_staging=False)

    def _remember(self, key: str, path: str):
        items = [p for p in self.settings.get(key, []) if p != path]
        items.insert(0, path)
        self.settings[key] = items[:8]

    def _load(self, use_staging: bool):
        mpath = self.master_var.get().strip().strip('"')
        spath = self.staging_var.get().strip().strip('"') if use_staging else ""
        if not mpath:
            messagebox.showinfo("CertLedger", "Choose the master workbook first.", parent=self.root)
            return
        if use_staging and not spath:
            messagebox.showinfo("CertLedger", "Choose the staging file, or press “Start without a staging file”.",
                                parent=self.root)
            return
        try:
            with self._busy("Reading the master workbook…"):
                self.session.load_master(mpath)
                if spath:
                    self._say("Reading the staging file…")
                    self.root.update_idletasks()
                    self.session.load_staging(spath)
                else:
                    self.session.start_manual_batch()
        except CertLedgerError as exc:
            self._error(exc)
            self._say("Could not load the files.")
            return

        self.settings["last_master"] = mpath
        self._remember("recent_master", mpath)
        self.cb_master["values"] = self.settings["recent_master"]
        if spath:
            self.settings["last_staging"] = spath
            self._remember("recent_staging", spath)
            self.cb_staging["values"] = self.settings["recent_staging"]
        save_settings(self.settings)

        resumed = self._offer_resume()
        self._batch_active = True
        self._clear_search()
        self.files_notice.set("")
        self._update_tab_states()
        self.refresh(group=0 if self.session.groups else None)
        self.nb.select(TAB_CERTS)
        n = len(self.session.groups)
        if resumed:
            self._say(f"Resumed your saved work: {n} certificate(s).")
        elif spath:
            self._say(f"Loaded {n} certificate(s) from the staging file. Review them, then type the certificate numbers.")
        else:
            self._say("Master loaded. Press “+ New certificate” to start typing.")

    def _update_tiles(self):
        s = self.session
        t = self.tile_vars
        if s.info is None:
            for v in t.values():
                v.set("–")
            return
        t["groups"].set(str(s.info.group_count))
        t["last_serial"].set(str(s.info.last_serial))
        t["next_serial"].set(str(s.info.last_serial + 1))
        t["last_cert"].set("–" if s.info.last_cert is None else str(s.info.last_cert))
        t["pages"].set(str(sum(1 for b in s.blocks if not b.manual)))
        t["rows"].set(str(s.total_rows))

    # ===================================================================== drafts
    def _draft_key(self) -> str:
        s = self.session
        if s.staging_sha:
            return s.staging_sha[:24]
        base = str(Path(s.master_path).resolve()) if s.master_path else "none"
        return "manual-" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]

    def _offer_resume(self) -> bool:
        got = load_draft(self._draft_key())
        if not got:
            return False
        data, mtime = got
        if data.get("staging_sha") != self.session.staging_sha:
            return False
        when = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        if not messagebox.askyesno(
            "Resume your work?",
            f"Unsaved work on this file was found (auto-saved {when}).\n\n"
            "Yes = continue where you left off.\nNo = start fresh and discard that draft.",
            parent=self.root,
        ):
            delete_draft(self._draft_key())
            return False
        try:
            self.session.apply_draft(data)
        except ValueError as exc:
            messagebox.showwarning("CertLedger", f"The draft could not be used and was discarded.\n\n{exc}",
                                   parent=self.root)
            delete_draft(self._draft_key())
            return False
        return True

    def _schedule_draft_save(self):
        if not self.session.dirty:
            return
        if self._draft_job is not None:
            self.after_cancel(self._draft_job)
        self._draft_job = self.after(900, self._save_draft_now)

    def _save_draft_now(self):
        self._draft_job = None
        s = self.session
        if s.info is None or not s.dirty:
            return
        if save_draft(self._draft_key(), s.draft_dict()):
            self.draft_var.set("Draft auto-saved " + datetime.now().strftime("%H:%M:%S"))

    def on_save_draft_as(self):
        if self.session.info is None:
            messagebox.showinfo("CertLedger", "Load the files first.", parent=self.root)
            return
        path = filedialog.asksaveasfilename(parent=self.root, title="Save draft", defaultextension=".json",
                                            filetypes=[("CertLedger draft", "*.json")])
        if not path:
            return
        try:
            Path(path).write_text(json.dumps(self.session.draft_dict(), ensure_ascii=False, indent=1),
                                  encoding="utf-8")
        except OSError as exc:
            self._error(exc)
            return
        self._say(f"Draft saved to {path}")

    def on_open_draft(self):
        if self.session.info is None:
            messagebox.showinfo("CertLedger", "Load the master file first (step 1).", parent=self.root)
            return
        path = filedialog.askopenfilename(parent=self.root, title="Open draft",
                                          filetypes=[("CertLedger draft", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.session.apply_draft(data)
        except (OSError, ValueError) as exc:
            self._error(exc)
            return
        self._batch_active = True
        self._clear_search()
        self._update_tab_states()
        self.refresh(group=0 if self.session.groups else None)
        self.nb.select(TAB_CERTS)
        self._say("Draft opened.")

    # ===================================================================== step 2: certificates
    def _build_certs(self):
        f = self.tab_certs
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        self._banner(f, "certs", 0)

        top = ttk.Frame(f)
        top.grid(row=1, column=0, sticky="ew", pady=(10, 6))
        top.columnconfigure(3, weight=1)
        lbl = ttk.Label(top, text="Search:")
        lbl.grid(row=0, column=0, padx=(0, 6))
        ToolTip(lbl, "Find a name, registry number or certificate number across ALL certificates "
                     "(Ctrl+F). Reordering is paused while a search is active.")
        self.search_entry = ttk.Entry(top, textvariable=self.search_var, width=32)
        self.search_entry.grid(row=0, column=1)
        self.search_entry.bind("<Escape>", lambda _e: self._clear_search())
        clear = ttk.Button(top, text="✕", width=3, style="Tool.TButton", command=self._clear_search)
        clear.grid(row=0, column=2, padx=4)
        ToolTip(clear, "Clear the search")
        ttk.Label(top, textvariable=self.summary_var, style="Muted.TLabel").grid(row=0, column=3, sticky="e", padx=8)
        self.btn_undo = ttk.Button(top, text="↶ Undo", style="Tool.TButton", command=self.on_undo_edit)
        self.btn_undo.grid(row=0, column=4, padx=2)
        ToolTip(self.btn_undo, "Undo the last change (Ctrl+Z)")
        self.btn_redo = ttk.Button(top, text="↷ Redo", style="Tool.TButton", command=self.on_redo_edit)
        self.btn_redo.grid(row=0, column=5, padx=2)
        ToolTip(self.btn_redo, "Redo (Ctrl+Y)")

        pw = ttk.PanedWindow(f, orient="horizontal")
        pw.grid(row=2, column=0, sticky="nsew")
        left = ttk.Frame(pw, padding=(0, 0, 6, 0))
        right = ttk.Frame(pw, padding=(6, 0, 0, 0))
        pw.add(left, weight=3)
        pw.add(right, weight=2)
        self._build_groups_panel(left)
        self._build_rows_panel(right)

    def _build_groups_panel(self, left):
        left.columnconfigure(0, weight=1)
        left.rowconfigure(2, weight=1)
        head = ttk.Frame(left)
        head.grid(row=0, column=0, sticky="ew")
        ttk.Label(head, text="Certificates", style="H2.TLabel").pack(side="left")
        ttk.Label(head, text="   one line = one group in the master", style="Muted.TLabel").pack(side="left")

        bar = ttk.Frame(left)
        bar.grid(row=1, column=0, sticky="ew", pady=(6, 6))
        self._btn(bar, "+ New certificate", self.on_new_group,
                  "Add an empty certificate after the selected one (Ctrl+N), then type its rows on the right.", padx=(0, 2))
        self._btn(bar, "Delete", self.on_delete_group, "Delete the selected certificate (can be undone).", "Danger.TButton")
        self._btn(bar, "▲", lambda: self._move_group(-1), "Move the certificate up (Alt+↑). Serials follow the order.")
        self._btn(bar, "▼", lambda: self._move_group(1), "Move the certificate down (Alt+↓).")
        self._btn(bar, "Merge with next", self.on_merge,
                  "Join this certificate and the next one into one (for a certificate that spans several pages).")
        mb = ttk.Menubutton(bar, text="Tools ▾")
        mb.pack(side="left", padx=2)
        menu = tk.Menu(mb, tearoff=0)
        mb["menu"] = menu
        menu.add_command(label="Suggest grouping (by page fullness)…", command=self.on_suggest)
        menu.add_command(label="Paste certificate numbers…", command=self.on_paste_certs)
        menu.add_command(label="Sort certificates by number", command=self.on_sort_groups)
        menu.add_separator()
        menu.add_command(label="Find & replace in names…", command=self.on_replace)

        cols = [("n", "#", 44, "center", False), ("state", "", 34, "center", False),
                ("serial", "Serial", 70, "center", False), ("cert", "Certificate no.", 120, "center", False),
                ("rows", "Rows", 56, "center", False), ("pages", "Pages", 90, "center", False),
                ("first", "First name", 200, "e", True)]
        frame, self.group_tree = make_tree(left, cols, height=14)
        frame.grid(row=2, column=0, sticky="nsew")
        self.group_tree.tag_configure("bad", foreground=COLORS["err"])
        self.group_tree.tag_configure("warn", foreground=COLORS["warn"])
        self.group_tree.bind("<<TreeviewSelect>>", self._on_group_select)
        self.group_tree.bind("<Double-1>", self._on_groups_dclick)
        for ev in ("<Button-3>", "<Button-2>"):
            self.group_tree.bind(ev, lambda e: popup_menu(self.group_tree, self.group_menu, e))
        DragHelper(self.group_tree, self._on_group_drop)
        self.groups_empty = tk.Label(
            self.group_tree, bg=COLORS["card"], fg=COLORS["muted"], justify="center",
            text="No certificates yet.\n\nPress “+ New certificate” to type one,\nor load a staging file in step 1.")

        cb = ttk.Frame(left)
        cb.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        ttk.Label(cb, text="Certificate number:").pack(side="left")
        self.cert_entry = ttk.Entry(cb, textvariable=self.cert_var, width=16)
        self.cert_entry.pack(side="left", padx=6)
        self.cert_entry.bind("<Return>", lambda _e: self.on_apply_cert())
        ToolTip(self.cert_entry, "The number printed on the certificate (رقم الشهاده). Arabic-Indic digits are fine.")
        self._btn(cb, "Apply ↵", self.on_apply_cert, "Save the number and jump to the next certificate.", "TButton")
        ttk.Label(cb, text="Enter = apply and go to the next certificate", style="Muted.TLabel").pack(side="left", padx=8)

        self.group_menu = tk.Menu(self, tearoff=0)
        self.group_menu.add_command(label="New certificate after this", command=self.on_new_group)
        self.group_menu.add_command(label="Delete certificate", command=self.on_delete_group)
        self.group_menu.add_separator()
        self.group_menu.add_command(label="Move up", command=lambda: self._move_group(-1))
        self.group_menu.add_command(label="Move down", command=lambda: self._move_group(1))
        self.group_menu.add_command(label="Merge with next", command=self.on_merge)

    def _build_rows_panel(self, right):
        right.columnconfigure(0, weight=1)
        right.rowconfigure(2, weight=1)
        ttk.Label(right, textvariable=self.rows_title, style="H2.TLabel").grid(row=0, column=0, sticky="w")

        bar = ttk.Frame(right)
        bar.grid(row=1, column=0, sticky="ew", pady=(6, 6))
        self._btn(bar, "+ Add row", self._focus_quick_add, "Type a new name and registry number below.", padx=(0, 2))
        self._btn(bar, "Delete", self.on_delete_rows, "Delete the selected rows (Delete key). Can be undone.", "Danger.TButton")
        self._btn(bar, "▲", lambda: self._move_rows(-1), "Move the selected rows up (Alt+↑).")
        self._btn(bar, "▼", lambda: self._move_rows(1), "Move the selected rows down (Alt+↓).")
        self._btn(bar, "Move to…", self.on_move_rows_to, "Move the selected rows to another certificate "
                  "(or drag them onto it in the list on the left).")
        self._btn(bar, "Split here", self.on_split_here, "The selected row and every row below it become a NEW certificate.")
        self._btn(bar, "A→Z", self.on_sort_rows, "Sort this certificate's rows by name.")

        cols = [("n", "#", 46, "center", False), ("name", "Name  (الاسم)", 340, "e", True),
                ("reg", "Registry no.", 120, "center", False), ("src", "Source", 110, "center", False)]
        frame, self.rows_tree = make_tree(right, cols, height=14, selectmode="extended")
        frame.grid(row=2, column=0, sticky="nsew")
        self.rows_tree.tag_configure("bad", foreground=COLORS["err"])
        self.rows_tree.tag_configure("warn", foreground=COLORS["warn"])
        self.rows_tree.bind("<Double-1>", self._on_rows_dclick)
        for ev in ("<Button-3>", "<Button-2>"):
            self.rows_tree.bind(ev, lambda e: popup_menu(self.rows_tree, self.row_menu, e))
        DragHelper(self.rows_tree, self._on_rows_drop)
        self.rows_empty = tk.Label(
            self.rows_tree, bg=COLORS["card"], fg=COLORS["muted"], justify="center",
            text="This certificate has no rows yet.\n\nType a name and registry number below\nand press Enter.")

        ttk.Label(right, text="Red = missing or wrong · amber = worth a look · double-click a cell to edit",
                  style="Muted.TLabel").grid(row=3, column=0, sticky="w", pady=(4, 0))

        qa = ttk.LabelFrame(right, text="Quick add a row", padding=8)
        qa.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        qa.columnconfigure(1, weight=1)
        ttk.Label(qa, text="Name").grid(row=0, column=0, sticky="w")
        self.qa_name_entry = ttk.Entry(qa, textvariable=self.qa_name, justify="right")
        self.qa_name_entry.grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Label(qa, text="Registry no.").grid(row=0, column=2, sticky="w")
        self.qa_reg_entry = ttk.Entry(qa, textvariable=self.qa_reg, width=14)
        self.qa_reg_entry.grid(row=0, column=3, padx=6)
        add = ttk.Button(qa, text="Add row", style="Tool.TButton", command=self.on_quick_add)
        add.grid(row=0, column=4)
        self.qa_name_entry.bind("<Return>", lambda _e: self.qa_reg_entry.focus_set())
        self.qa_reg_entry.bind("<Return>", lambda _e: self.on_quick_add())
        self.qa_preview = tk.Label(qa, textvariable=self.qa_name, anchor="e", justify="right",
                                   font=(self.fonts.family, 13), bg=COLORS["card"], fg=COLORS["text"],
                                   relief="solid", bd=1, padx=8, pady=4)
        self.qa_preview.grid(row=1, column=0, columnspan=5, sticky="ew", pady=(6, 0))
        ToolTip(self.qa_preview, "How the typed name really looks. While typing Arabic the caret can appear "
                                 "on the wrong side; the text itself is correct.")
        ttk.Label(qa, text="Enter in the name box moves to the registry box; Enter there adds the row "
                           "after the selected row.", style="Muted.TLabel", wraplength=420,
                  justify="left").grid(row=2, column=0, columnspan=5, sticky="w", pady=(4, 0))

        self.row_menu = tk.Menu(self, tearoff=0)
        self.row_menu.add_command(label="Edit name  (F2)", command=self._edit_selected_row)
        self.row_menu.add_command(label="Delete rows", command=self.on_delete_rows)
        self.row_menu.add_separator()
        self.row_menu.add_command(label="Move up", command=lambda: self._move_rows(-1))
        self.row_menu.add_command(label="Move down", command=lambda: self._move_rows(1))
        self.row_menu.add_command(label="Move to certificate…", command=self.on_move_rows_to)
        self.row_menu.add_command(label="Split here (new certificate from this row)", command=self.on_split_here)

    # ---- drawing -------------------------------------------------------
    def refresh(self, group: Optional[int] = None, rows: Optional[List[int]] = None):
        """Redraw both tables. group / rows: what to select afterwards."""
        self._fill_groups(group)
        self._fill_rows(rows)
        self._update_summary()
        self._update_undo_state()
        self._schedule_draft_save()

    def _fill_groups(self, select: Optional[int] = None):
        s = self.session
        tree = self.group_tree
        prev = select if select is not None else self._cur_group()
        tree.delete(*tree.get_children())
        self._states = []
        if s.info is None:
            self.groups_empty.place_forget()
            return
        counts = Counter(g.cert_number for g in s.groups if g.cert_number is not None)
        base = s.info.last_serial + 1
        visible: List[int] = []
        for i, g in enumerate(s.groups):
            rows = s.group_rows(i)
            if not rows:
                state = "bad"
            elif g.cert_number is None:
                state = "warn"
            elif counts[g.cert_number] > 1 or g.cert_number in s.info.certs:
                state = "warn"
            else:
                state = "ok"
            self._states.append(state)
            if self._match is not None and i not in self._match:
                continue
            mark = {"ok": "✓", "warn": "!", "bad": "✗"}[state]
            tree.insert("", "end", iid=str(i), tags=(state,), values=(
                i + 1, mark, base + i, "" if g.cert_number is None else g.cert_number, len(rows),
                _fmt_pages(s.group_pages(i)), rows[0].name if rows else ""))
            visible.append(i)
        if visible:
            self.groups_empty.place_forget()
            pick = prev if prev in visible else visible[0]
            tree.selection_set(str(pick))
            tree.focus(str(pick))
            tree.see(str(pick))
        else:
            self.groups_empty.configure(text=("No certificate matches your search." if self._match is not None else
                                              "No certificates yet.\n\nPress “+ New certificate” to type one,\n"
                                              "or load a staging file in step 1."))
            self.groups_empty.place(relx=0.5, rely=0.5, anchor="center")

    def _row_flag(self, r) -> str:
        if not r.name or r.reg is None:
            return "bad"
        if isinstance(r.reg, int):
            if r.reg <= 0:
                return "bad"
        elif not (r.reg.isascii() and r.reg.isdigit()):
            return "bad"
        else:
            return "warn"
        if _LATIN.search(r.name) or any(ch.isdigit() for ch in r.name) or len(r.name.split()) < 2:
            return "warn"
        return ""

    def _fill_rows(self, select: Optional[List[int]] = None):
        s = self.session
        tree = self.rows_tree
        tree.delete(*tree.get_children())
        gi = self._cur_group()
        self._shown_group = gi
        if gi is None or s.info is None or gi >= len(s.groups):
            self.rows_title.set("No certificate selected")
            self.cert_var.set("")
            self.rows_empty.place_forget()
            return
        rows = s.group_rows(gi)
        allowed = None if self._match is None else self._match.get(gi, set())
        for n, r in enumerate(rows):
            if allowed is not None and n not in allowed:
                continue
            flag = self._row_flag(r)
            tree.insert("", "end", iid=str(n), tags=(flag,) if flag else (), values=(
                n + 1, r.name, "" if r.reg is None else r.reg,
                f"file row {r.staging_row}" if r.staging_row else "added by hand"))
        if select:
            valid = [str(n) for n in select if tree.exists(str(n))]
            if valid:
                tree.selection_set(valid)
                tree.see(valid[0])
        cert = s.groups[gi].cert_number
        self.cert_var.set("" if cert is None else str(cert))
        self.rows_title.set(f"Certificate #{gi + 1} · serial {s.info.last_serial + 1 + gi} · {len(rows)} row(s)")
        if not rows:
            self.rows_empty.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.rows_empty.place_forget()

    def _update_summary(self):
        s = self.session
        self._update_tiles()
        if s.info is None:
            self.summary_var.set("")
            return
        total = len(s.groups)
        if total == 0:
            self.summary_var.set("No certificates yet")
            return
        rows = s.total_rows
        need = sum(1 for st in self._states if st != "ok")
        base = s.info.last_serial + 1
        self.summary_var.set("  ·  ".join([
            f"{total} certificate(s)", f"{rows} row(s)",
            "all ready ✓" if need == 0 else f"{need} need attention",
            f"serials {base}–{base + total - 1}"]))

    def _update_undo_state(self):
        s = self.session
        self.btn_undo.state(["!disabled" if s.can_undo_edit else "disabled"])
        self.btn_redo.state(["!disabled" if s.can_redo_edit else "disabled"])

    # ---- selection / search --------------------------------------------------
    def _on_group_select(self, _e=None):
        if self._cur_group() == self._shown_group:
            return
        self._fill_rows(None)

    def focus_search(self):
        if str(self.nb.tab(TAB_CERTS, "state")) != "normal":
            return
        self.nb.select(TAB_CERTS)
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")

    def _on_search_changed(self, *_):
        if self._filter_job is not None:
            self.after_cancel(self._filter_job)
        self._filter_job = self.after(220, self._apply_search)

    def _apply_search(self):
        self._filter_job = None
        q = self.search_var.get().strip()
        new = self.session.matching_groups(q) if (q and self.session.info is not None) else None
        if new is None and self._match is None:
            return
        self._match = new
        self.refresh()
        if new is not None:
            self._say(f"{len(new)} certificate(s) match “{q}”. Press Esc or ✕ to show everything.")

    def _clear_search(self):
        had = self._match is not None
        self.search_var.set("")
        if self._filter_job is not None:
            self.after_cancel(self._filter_job)
            self._filter_job = None
        self._match = None
        if had:
            self.refresh()

    # ---- certificate operations ------------------------------------------------
    def on_new_group(self):
        if self.session.info is None or not self._batch_active:
            return
        self._clear_search()
        gi = self._cur_group()
        pos = self.session.add_group(at=None if gi is None else gi + 1)
        self.nb.select(TAB_CERTS)
        self.refresh(group=pos)
        self.cert_entry.focus_set()
        self._say("New certificate added. Type its number on the left, then its rows on the right.")

    def on_delete_group(self):
        gi = self._cur_group()
        if gi is None:
            return
        n = len(self.session.group_rows(gi))
        if n and not messagebox.askyesno(
                "Delete certificate",
                f"Delete certificate #{gi + 1} and its {n} row(s)?\n\nYou can bring it back with Undo (Ctrl+Z).",
                parent=self.root):
            return
        if self._try(self.session.delete_group, gi) is _FAIL:
            return
        left = len(self.session.groups)
        self.refresh(group=max(0, min(gi, left - 1)) if left else None)
        self._say(f"Certificate #{gi + 1} deleted. Press Ctrl+Z to undo.")

    def _move_group(self, delta: int):
        if not self._no_filter():
            return
        gi = self._cur_group()
        if gi is None:
            return
        new = self._try(self.session.shift_groups, [gi], delta)
        if new is _FAIL:
            return
        self.refresh(group=new[0])

    def on_merge(self):
        gi = self._cur_group()
        if gi is None or not self._no_filter():
            return
        if self._try(self.session.merge_with_next, gi) is _FAIL:
            return
        self.refresh(group=gi)
        self._say(f"Certificate #{gi + 1} now includes the next one.")

    def on_split_here(self):
        gi = self._cur_group()
        sel = self._sel_rows()
        if gi is None:
            return
        if not sel:
            self._say("Select the row where the NEW certificate should start, then press “Split here”.")
            return
        new = self._try(self.session.split_at_row, gi, sel[0])
        if new is _FAIL:
            return
        self.refresh(group=new)
        self.cert_entry.focus_set()
        self._say("Split done. Type the new certificate's number.")

    def on_apply_cert(self):
        gi = self._cur_group()
        if gi is None:
            return
        if self._try(self.session.set_cert, gi, self.cert_var.get()) is _FAIL:
            return
        visible = [int(i) for i in self.group_tree.get_children()]
        k = visible.index(gi) if gi in visible else -1
        nxt = visible[k + 1] if 0 <= k < len(visible) - 1 else gi
        self.refresh(group=nxt)
        self.cert_entry.focus_set()
        self.cert_entry.select_range(0, "end")

    def on_suggest(self):
        if not self.session.blocks:
            self._say("Nothing to group: load a staging file first.")
            return
        if not messagebox.askyesno(
                "Suggest grouping",
                "Group the PDF pages into certificates automatically: a full page continues on the next page, "
                "a short page ends the certificate.\n\nThis replaces the current grouping and discards your edits to rows and "
                "certificates (you can undo with Ctrl+Z). Continue?", parent=self.root):
            return
        count = self._try(self.session.suggest_grouping)
        if count is _FAIL:
            return
        self._clear_search()
        self.refresh(group=0)
        messagebox.showinfo("Suggest grouping", f"{count} certificate(s). Please review them before continuing.",
                            parent=self.root)

    def on_sort_groups(self):
        if not self._no_filter():
            return
        if self.session.sort_groups_by_cert():
            self.refresh()
            self._say("Certificates sorted by number (empty numbers last). Serials follow the new order.")
        else:
            self._say("Already sorted.")

    def on_paste_certs(self):
        s = self.session
        if not s.groups:
            self._say("There are no certificates to number yet.")
            return
        win = tk.Toplevel(self.root)
        win.title("Paste certificate numbers")
        win.transient(self.root)
        win.configure(background=COLORS["bg"])
        n = len(s.groups)
        ttk.Label(win, wraplength=480, justify="left",
                  text=f"Paste {n} certificate number(s), in the same order as the list (first = certificate #1). "
                       "Spaces, commas and new lines all work.").pack(padx=14, pady=(14, 6), anchor="w")
        box = tk.Text(win, width=44, height=14, font=self.fonts.mono, relief="flat", highlightthickness=1,
                      highlightbackground=COLORS["border"], bg=COLORS["card"], fg=COLORS["text"],
                      insertbackground=COLORS["text"], padx=8, pady=6)
        box.pack(padx=14, pady=4, fill="both", expand=True)
        counter = tk.StringVar(value=f"0 of {n} numbers")
        ttk.Label(win, textvariable=counter, style="Muted.TLabel").pack(anchor="w", padx=14)

        def update(_e=None):
            got = len([t for t in _SPLIT.split(box.get("1.0", "end")) if t])
            counter.set(f"{got} of {n} numbers" + ("  ✓" if got == n else ""))

        def apply():
            if self._try(s.set_certs_bulk, box.get("1.0", "end")) is _FAIL:
                return
            win.destroy()
            self.refresh()
            self._say("Certificate numbers applied.")

        box.bind("<KeyRelease>", update)
        ttk.Button(win, text="Apply", style="Primary.TButton", command=apply).pack(pady=12)
        box.focus_set()
        self._center(win)

    def on_replace(self):
        if self.session.info is None or not self.session.blocks:
            self._say("Nothing to replace yet.")
            return
        old = ask_text(self.root, "Find & replace", "Find this text in the names:", self.fonts)
        if not old or not old.strip():
            return
        old = old.strip()
        new = ask_text(self.root, "Find & replace", f"Replace “{old}” with (leave empty to delete it):", self.fonts)
        if new is None:
            return
        new = new.strip()
        count = self._try(self.session.replace_text, old, new)
        if count is _FAIL:
            return
        self.refresh()
        self._say(f"Replaced in {count} name(s)." + ("" if not count else " Press Ctrl+Z to undo."))

    # ---- row operations --------------------------------------------------------
    def _focus_quick_add(self):
        self.qa_name_entry.focus_set()

    def on_quick_add(self):
        gi = self._cur_group()
        if gi is None:
            self._say("Create or select a certificate first.")
            return
        name = self.qa_name.get().strip()
        reg = self.qa_reg.get().strip()
        if not name and not reg:
            self.qa_name_entry.focus_set()
            return
        sel = self._sel_rows()
        pos = self._try(self.session.add_row, gi, name, reg, sel[-1] + 1 if sel else None)
        if pos is _FAIL:
            return
        self.qa_name.set("")
        self.qa_reg.set("")
        self.refresh(group=gi, rows=[pos])
        self.qa_name_entry.focus_set()
        self._say("Row added.")

    def on_delete_rows(self):
        gi = self._cur_group()
        sel = self._sel_rows()
        if gi is None or not sel:
            return
        if self._try(self.session.delete_rows, gi, sel) is _FAIL:
            return
        left = len(self.session.group_rows(gi))
        self.refresh(group=gi, rows=[min(sel[0], left - 1)] if left else None)
        self._say(f"Deleted {len(sel)} row(s). Press Ctrl+Z to undo.")

    def _move_rows(self, delta: int):
        if not self._no_filter():
            return
        gi = self._cur_group()
        sel = self._sel_rows()
        if gi is None or not sel:
            return
        new = self._try(self.session.shift_rows, gi, sel, delta)
        if new is _FAIL:
            return
        self.refresh(group=gi, rows=new)

    def on_move_rows_to(self):
        gi = self._cur_group()
        sel = self._sel_rows()
        total = len(self.session.groups)
        if gi is None or not sel or total < 2:
            self._say("Select one or more rows (and have at least two certificates) first.")
            return
        target = simpledialog.askinteger(
            "Move rows", f"Move {len(sel)} row(s) to certificate number (1–{total}):",
            minvalue=1, maxvalue=total, parent=self.root)
        if target is None:
            return
        self._move_to_group(gi, sel, target - 1)

    def _move_to_group(self, gi: int, positions: List[int], target: int):
        if target == gi:
            self._say("Those rows are already in that certificate.")
            return
        done = self._try(self.session.move_rows, gi, positions, target)
        if done is _FAIL:
            return
        left = len(self.session.group_rows(gi))
        self.refresh(group=gi, rows=[min(positions[0], left - 1)] if left else None)
        self._say(f"Moved {done} row(s) to certificate #{target + 1}. Press Ctrl+Z to undo.")

    def on_sort_rows(self):
        gi = self._cur_group()
        if gi is None or not self._no_filter():
            return
        if self.session.sort_rows(gi):
            self.refresh(group=gi)
            self._say("Rows sorted A→Z.")
        else:
            self._say("Already sorted.")

    # ---- inline editing ----------------------------------------------------------
    def _on_rows_dclick(self, e):
        tree = self.rows_tree
        if tree.identify_region(e.x, e.y) != "cell":
            return None
        item = tree.identify_row(e.y)
        if not item:
            return None
        self._edit_row_cell(item, tree.identify_column(e.x))
        # "break" stops Tk's own Treeview click handler, which would otherwise take the keyboard focus
        # back from the editor a moment later and close it immediately.
        return "break"

    def _edit_selected_row(self):
        sel = self.rows_tree.selection()
        if sel:
            self._edit_row_cell(sel[0], "#2")

    def _edit_row_cell(self, item: str, col: str):
        cid = self.rows_tree["columns"][int(col[1:]) - 1]
        if cid not in ("name", "reg"):
            return
        gi = self._cur_group()
        if gi is None:
            return
        n = int(item)
        row = self.session.group_rows(gi)[n]

        if cid == "name":
            # Arabic names are edited word by word: Tk's Entry has no bidirectional caret/selection.
            new = edit_name(self.root, row.name, self.fonts, f"Edit name — certificate #{gi + 1}, row {n + 1}")
            if new is None:
                return
            if self._try(self.session.update_row, gi, n, name=new) is _FAIL:
                return
            self.refresh(group=gi, rows=[n])
            return

        def commit(_it, _c, value):
            if self._try(self.session.update_row, gi, n, reg_text=value) is _FAIL:
                return
            self.refresh(group=gi, rows=[n])

        edit_cell(self.rows_tree, item, col, "" if row.reg is None else str(row.reg), commit)

    def _on_groups_dclick(self, e):
        tree = self.group_tree
        if tree.identify_region(e.x, e.y) != "cell":
            return None
        item = tree.identify_row(e.y)
        col = tree.identify_column(e.x)
        if not item or tree["columns"][int(col[1:]) - 1] != "cert":
            return None
        gi = int(item)
        cert = self.session.groups[gi].cert_number

        def commit(_it, _c, value):
            if self._try(self.session.set_cert, gi, value) is _FAIL:
                return
            self.refresh(group=gi)

        edit_cell(tree, item, col, "" if cert is None else str(cert), commit)
        return "break"

    # ---- drag & drop ----------------------------------------------------------------
    def _on_group_drop(self, items, e):
        if not self._no_filter():
            return
        target = self.group_tree.identify_row(e.y)
        if not target or target == items[0]:
            return
        new = self._try(self.session.move_group, int(items[0]), int(target))
        if new is _FAIL:
            return
        self.refresh(group=new)
        self._say("Certificate moved. Serial numbers follow the new order.")

    def _on_rows_drop(self, items, e):
        gi = self._cur_group()
        if gi is None:
            return
        positions = sorted(int(i) for i in items)
        w = self.winfo_containing(e.x_root, e.y_root)
        if w is self.group_tree:
            y = e.y_root - self.group_tree.winfo_rooty()
            target = self.group_tree.identify_row(y)
            if target:
                self._move_to_group(gi, positions, int(target))
        elif w is self.rows_tree:
            if len(positions) != 1:
                self._say("Drag one row at a time to reorder, or use the ▲ ▼ buttons.")
                return
            if not self._no_filter():
                return
            y = e.y_root - self.rows_tree.winfo_rooty()
            target = self.rows_tree.identify_row(y)
            if not target:
                return
            new = self._try(self.session.move_row, gi, positions[0], int(target))
            if new is _FAIL:
                return
            self.refresh(group=gi, rows=[new])

    # ---- keyboard ----------------------------------------------------------------------
    def _on_delete_key(self):
        try:
            w = self.focus_get()
        except KeyError:
            return
        if w is self.rows_tree:
            self.on_delete_rows()
        elif w is self.group_tree:
            self.on_delete_group()

    def _on_alt_move(self, delta: int):
        try:
            w = self.focus_get()
        except KeyError:
            return
        if w is self.rows_tree:
            self._move_rows(delta)
        elif w is self.group_tree:
            self._move_group(delta)

    def on_undo_edit(self):
        if self.session.undo_edit():
            self.refresh()
            self._say("Undid the last change.")
        else:
            self._say("Nothing to undo.")

    def on_redo_edit(self):
        if self.session.redo_edit():
            self.refresh()
            self._say("Redid the change.")
        else:
            self._say("Nothing to redo.")

    # ===================================================================== step 3: checks
    def _build_checks(self):
        f = self.tab_checks
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        self._banner(f, "checks", 0)

        top = ttk.Frame(f)
        top.grid(row=1, column=0, sticky="ew", pady=(10, 6))
        ttk.Button(top, text="Run checks again", command=self.on_run_checks).pack(side="left")
        self.badges = {}
        for sev, color in ((ERROR, COLORS["err"]), (WARNING, COLORS["warn"]), (INFO, COLORS["muted"])):
            lbl = tk.Label(top, textvariable=self.badge_vars[sev], bg=COLORS["bg"], fg=color, font=self.fonts.bold)
            lbl.pack(side="left", padx=(16, 0))
            self.badges[sev] = lbl
        ttk.Label(top, text="   Show:").pack(side="left")
        for sev, label in ((ERROR, "errors"), (WARNING, "warnings"), (INFO, "notes")):
            ttk.Checkbutton(top, text=label, variable=self.sev_vars[sev],
                            command=self._render_issues).pack(side="left", padx=4)

        cols = [("sev", "Severity", 90, "w", False), ("code", "Check", 190, "w", False),
                ("where", "Where", 250, "w", False), ("msg", "Message", 520, "w", True)]
        frame, self.issue_tree = make_tree(f, cols, height=10)
        frame.grid(row=2, column=0, sticky="nsew")
        self.issue_tree.tag_configure(ERROR, foreground=COLORS["err"])
        self.issue_tree.tag_configure(WARNING, foreground=COLORS["warn"])
        self.issue_tree.tag_configure(INFO, foreground=COLORS["muted"])
        self.issue_tree.bind("<<TreeviewSelect>>", self._on_issue_select)
        self.issue_tree.bind("<Double-1>", lambda _e: self._goto_issue())
        self.issues_empty = tk.Label(self.issue_tree, bg=COLORS["card"], fg=COLORS["ok"], font=self.fonts.heading,
                                     text="")

        card = ttk.Frame(f, style="Card.TFrame", padding=12)
        card.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        card.columnconfigure(0, weight=1)
        ttk.Label(card, textvariable=self.detail_title, style="CardH2.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(card, textvariable=self.detail_meaning, style="Card.TLabel", wraplength=860,
                  justify="left").grid(row=1, column=0, sticky="w", pady=(2, 0))
        ttk.Label(card, textvariable=self.detail_fix, style="Card.TLabel", wraplength=860,
                  justify="left").grid(row=2, column=0, sticky="w", pady=(2, 0))
        ttk.Button(card, text="Go to this item", command=self._goto_issue).grid(row=0, column=1, rowspan=3, padx=(12, 0))

        nav = ttk.Frame(f)
        nav.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        ttk.Button(nav, text="← Back to certificates", command=lambda: self.nb.select(TAB_CERTS)).pack(side="left")
        self.btn_to_append = ttk.Button(nav, text="Continue to Append →", style="Primary.TButton",
                                        command=lambda: self.nb.select(TAB_APPEND))
        self.btn_to_append.pack(side="right")

    def on_run_checks(self):
        s = self.session
        if s.info is None:
            return
        self._all_issues = []
        if not s.ready:
            self._render_issues()
            self.issues_empty.configure(text="Nothing to check yet.\nAdd at least one certificate in step 2.")
            self.issues_empty.place(relx=0.5, rely=0.5, anchor="center")
            return
        try:
            with self._busy("Running checks…"):
                self._all_issues = s.run_checks()
        except CertLedgerError as exc:
            self._error(exc)
            return
        self._render_issues()
        errs = sum(1 for i in self._all_issues if i.severity == ERROR)
        self._say("Checks finished: " + ("no errors." if not errs else f"{errs} error(s) to fix."))

    def _render_issues(self):
        tree = self.issue_tree
        tree.delete(*tree.get_children())
        self._shown_issues = {}
        counts = {ERROR: 0, WARNING: 0, INFO: 0}
        for i in self._all_issues:
            counts[i.severity] = counts.get(i.severity, 0) + 1
        n = 0
        for i in self._all_issues:
            if not self.sev_vars.get(i.severity, self.sev_vars[INFO]).get():
                continue
            iid = str(n)
            n += 1
            self._shown_issues[iid] = i
            where = (i.where or "").replace("staging row 0", "added by hand")
            tree.insert("", "end", iid=iid, tags=(i.severity,),
                        values=(_SEV_LABEL.get(i.severity, i.severity), i.code, where, i.message))
        self.badge_vars[ERROR].set(f"{counts[ERROR]} error(s)")
        self.badge_vars[WARNING].set(f"{counts[WARNING]} warning(s)")
        self.badge_vars[INFO].set(f"{counts[INFO]} note(s)")
        if self.session.ready and not self._all_issues:
            self.issues_empty.configure(text="✓  All checks passed.\nNothing to fix.")
            self.issues_empty.place(relx=0.5, rely=0.5, anchor="center")
        elif n == 0 and self._all_issues:
            self.issues_empty.configure(text="Everything is hidden by the “Show” filters above.")
            self.issues_empty.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.issues_empty.place_forget()
        self.btn_to_append.state(["disabled" if counts[ERROR] else "!disabled"])
        self.detail_title.set("Select a line above to see what it means.")
        self.detail_meaning.set("")
        self.detail_fix.set("")

    def _selected_issue(self) -> Optional[Issue]:
        sel = self.issue_tree.selection()
        return self._shown_issues.get(sel[0]) if sel else None

    def _on_issue_select(self, _e=None):
        issue = self._selected_issue()
        if issue is None:
            return
        title, meaning, fix = texts.CHECK_HELP.get(
            issue.code, (issue.code, issue.message, "Review the item and correct it if needed."))
        self.detail_title.set(f"{title}   ({issue.code})")
        self.detail_meaning.set("What it means: " + meaning)
        self.detail_fix.set("What to do: " + fix)

    def _locate_issue(self, issue: Issue):
        s = self.session
        w = issue.where or ""
        gi = None
        m = _RE_GROUP.search(w)
        if m and s.info is not None:
            gi = int(m.group(1)) - (s.info.last_serial + 1)
        else:
            m = _RE_PAGE.search(w)
            if m:
                blk = int(m.group(1)) - 1
                for i, g in enumerate(s.groups):
                    if blk in g.block_indices:
                        gi = i
                        break
        if gi is None or not (0 <= gi < len(s.groups)):
            return None
        pos = None
        m = _RE_ROW.search(w)
        if m and int(m.group(1)) > 0:
            want = int(m.group(1))
            for n, r in enumerate(s.group_rows(gi)):
                if r.staging_row == want:
                    pos = n
                    break
        return gi, pos

    def _goto_issue(self):
        issue = self._selected_issue()
        if issue is None:
            return
        loc = self._locate_issue(issue)
        if loc is None:
            self._say("This message is not tied to a single row.")
            return
        gi, pos = loc
        self._clear_search()
        self.nb.select(TAB_CERTS)
        self.refresh(group=gi, rows=[pos] if pos is not None else None)
        self._say(f"Showing certificate #{gi + 1}" + (f", row {pos + 1}." if pos is not None else "."))

    # ===================================================================== step 4: append
    def _build_append(self):
        f = self.tab_append
        f.columnconfigure(0, weight=1)
        f.rowconfigure(5, weight=1)
        self._banner(f, "append", 0)

        tiles = ttk.Frame(f)
        tiles.grid(row=1, column=0, sticky="ew", pady=(10, 6))
        for k, (key, title) in enumerate((("certs", "Certificates to add"), ("rows", "Rows to add"),
                                          ("serials", "Serial numbers"), ("after", "Written after row"))):
            tiles.columnconfigure(k, weight=1, uniform="at")
            StatTile(tiles, title, self.append_tiles[key]).grid(row=0, column=k, sticky="ew", padx=(0 if k == 0 else 6, 0))

        self.append_status = tk.Label(f, textvariable=self.append_status_var, anchor="w", bg=COLORS["bg"],
                                      fg=COLORS["muted"], font=self.fonts.bold)
        self.append_status.grid(row=2, column=0, sticky="w", pady=(2, 6))

        out = ttk.LabelFrame(f, text="Where should the result go?", padding=10)
        out.grid(row=3, column=0, sticky="ew")
        out.columnconfigure(1, weight=1)
        ttk.Radiobutton(out, text="Append to the master file (a backup is made first)", variable=self.mode_var,
                        value="master", command=self._on_mode_changed).grid(row=0, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Radiobutton(out, text="Export as a new .xlsx file (the master is not changed; macros are not included)",
                        variable=self.mode_var, value="export",
                        command=self._on_mode_changed).grid(row=1, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Label(out, text="Export folder:").grid(row=2, column=0, sticky="w", padx=(26, 4), pady=2)
        ttk.Entry(out, textvariable=self.export_dir_var).grid(row=2, column=1, sticky="ew", padx=4)
        ttk.Button(out, text="Browse…", command=self._browse_export_dir).grid(row=2, column=2, padx=6)
        ttk.Label(out, textvariable=self.export_where, style="Muted.TLabel", justify="left",
                  wraplength=900).grid(row=3, column=0, columnspan=3, sticky="w", padx=(26, 0), pady=(2, 0))

        bar = ttk.Frame(f)
        bar.grid(row=4, column=0, sticky="w", pady=10)
        self.btn_append = ttk.Button(bar, text="Append to the master file", style="Primary.TButton",
                                     command=self.on_append)
        self.btn_append.pack(side="left")
        ttk.Button(bar, text="Undo last append", command=self.on_undo).pack(side="left", padx=10)
        ToolTip(bar.winfo_children()[-1], "Restore the master from the backup made by the last append.")
        self.btn_open_out = ttk.Button(bar, text="Open last export", command=self._open_last_output)
        self.btn_open_out.pack(side="left")
        self.btn_open_out.state(["disabled"])

        logf = ttk.Frame(f)
        logf.grid(row=5, column=0, sticky="nsew")
        logf.rowconfigure(0, weight=1)
        logf.columnconfigure(0, weight=1)
        self.log_box = tk.Text(logf, height=8, state="disabled", wrap="word", font=self.fonts.mono,
                               bg=COLORS["card"], fg=COLORS["text"], relief="flat", highlightthickness=1,
                               highlightbackground=COLORS["border"], padx=8, pady=6)
        self.log_box.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(logf, command=self.log_box.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.log_box.configure(yscrollcommand=sb.set)
        self._refresh_export_where()

    def _log(self, text: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{datetime.now().strftime('%H:%M:%S')}] {text}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _on_mode_changed(self):
        self._refresh_export_where()
        self.btn_append.configure(
            text="Export as .xlsx" if self.mode_var.get() == "export" else "Append to the master file")

    def _browse_export_dir(self):
        path = filedialog.askdirectory(parent=self.root, title="Export folder")
        if path:
            self.export_dir_var.set(path)

    def _export_target_text(self) -> str:
        from ..config import EXPORT_DIRNAME

        chosen = self.export_dir_var.get().strip()
        if chosen:
            return str(Path(chosen) / "<master name>_export_<date-time>.xlsx")
        master = self.master_var.get().strip()
        if master:
            return str(Path(master).parent / EXPORT_DIRNAME / "<master name>_export_<date-time>.xlsx")
        return "(choose the master file first)"

    def _refresh_export_where(self):
        if self.mode_var.get() == "export":
            self.export_where.set("Will be saved to: " + self._export_target_text())
        else:
            self.export_where.set("Export is off: the master file itself will be updated (after a backup).")

    def _refresh_append_tab(self):
        s = self.session
        self._refresh_export_where()
        t = self.append_tiles
        for v in t.values():
            v.set("–")
        self.btn_append.state(["disabled"])
        if s.info is None or not self._batch_active:
            self.append_status.configure(fg=COLORS["muted"])
            self.append_status_var.set("Nothing to append. Load your files in step 1.")
            return
        try:
            plan = s.build_plan()
        except CertLedgerError as exc:
            self.append_status.configure(fg=COLORS["muted"])
            self.append_status_var.set(str(exc))
            return
        try:
            issues = s.run_checks()
        except CertLedgerError as exc:
            self._error(exc)
            return
        errs = sum(1 for i in issues if i.severity == ERROR)
        warns = sum(1 for i in issues if i.severity == WARNING)
        last = plan.groups[-1].serial
        t["certs"].set(str(len(plan.groups)))
        t["rows"].set(str(plan.total_rows))
        t["serials"].set(f"{plan.start_serial}–{last}")
        t["after"].set(str(s.info.last_used_row))
        if errs:
            self.append_status.configure(fg=COLORS["err"])
            self.append_status_var.set(f"✗ {errs} error(s) must be fixed first — see step 3.")
        elif warns:
            self.append_status.configure(fg=COLORS["warn"])
            self.append_status_var.set(f"! {warns} warning(s): you will be asked to confirm. You can review them in step 3.")
            self.btn_append.state(["!disabled"])
        else:
            self.append_status.configure(fg=COLORS["ok"])
            self.append_status_var.set("✓ All checks passed — ready.")
            self.btn_append.state(["!disabled"])

    def on_append(self):
        s = self.session
        try:
            issues = s.run_checks()
        except CertLedgerError as exc:
            self._error(exc)
            return
        if s.has_errors():
            self.nb.select(TAB_CHECKS)
            messagebox.showerror("CertLedger", "Fix the errors first (see the Checks tab).", parent=self.root)
            return
        warns = sum(1 for i in issues if i.severity == WARNING)
        if warns and not messagebox.askyesno("Warnings", f"There are {warns} warning(s). Append anyway?",
                                             parent=self.root):
            return
        export = self.mode_var.get() == "export"
        n_certs = len(s.groups)
        n_rows = s.total_rows
        if export:
            if not messagebox.askyesno(
                    "Confirm export",
                    f"Export {n_certs} certificate(s), {n_rows} rows, as a new .xlsx file to:\n"
                    f"{self._export_target_text()}\n\nThe master is not changed. Continue?", parent=self.root):
                return
        elif not messagebox.askyesno(
                "Confirm",
                f"Append {n_certs} certificate(s), {n_rows} rows, to the master file now?\n"
                "A backup is made first and you can undo it afterwards.", parent=self.root):
            return

        key = self._draft_key()
        try:
            with self._busy("Writing and verifying… please wait."):
                if export:
                    result = s.export_xlsx(self.export_dir_var.get().strip() or None)
                else:
                    result = s.append()
        except CertLedgerError as exc:
            self._error(exc)
            self._say("Nothing was changed.")
            return

        if self._draft_job is not None:
            self.after_cancel(self._draft_job)
            self._draft_job = None
        delete_draft(key)
        self.draft_var.set("")
        self.settings["export_dir"] = self.export_dir_var.get().strip()
        save_settings(self.settings)

        self._log(f"Appended {result.groups_added} group(s), {result.rows_added} rows "
                  f"(rows {result.first_row}-{result.last_row}, last serial {result.last_serial}).")
        if result.backup_path:
            self._log(f"Backup: {result.backup_path}")
        self._log(f"Saved: {result.output_path}")
        if not result.in_place:
            self._last_output = Path(result.output_path)
            self.btn_open_out.state(["!disabled"])

        self._batch_active = False
        self._clear_search()
        self.refresh()
        self._update_tab_states()
        self.files_notice.set(f"✓ Done — {result.groups_added} certificate(s) written. "
                              "Load the next staging file to continue.")
        self._say("Finished and verified.")
        if result.in_place:
            messagebox.showinfo("Done", "Append finished and verified.\nA backup of the previous master was saved.",
                                parent=self.root)
        elif messagebox.askyesno("Done", f"Export finished and verified.\n\n{result.output_path}\n\nOpen the folder?",
                                 parent=self.root):
            _open_path(Path(result.output_path).parent)
        self.nb.select(TAB_FILES)

    def _open_last_output(self):
        if self._last_output is not None and not _open_path(self._last_output.parent):
            self._say("Could not open the folder.")

    def on_undo(self):
        s = self.session
        if s.master_path is None:
            path = self.master_var.get().strip().strip('"')
            if not path:
                messagebox.showinfo("Undo", "Choose the master file first (step 1).", parent=self.root)
                return
            s.master_path = Path(path)
        if not messagebox.askyesno("Undo", "Restore the master from the backup of the last append?",
                                   parent=self.root):
            return
        entry = self._try(s.undo)
        if entry is _FAIL:
            return
        self._log(f"Undid append {entry.get('id')} ({entry.get('rows_added')} rows).")
        self._update_tiles()
        self._update_tab_states()
        self.files_notice.set("Undone: the master was restored from the backup.")
        self._say("The master was restored.")
        messagebox.showinfo("Undo", "The master was restored.", parent=self.root)

    # ===================================================================== master data viewer
    def _build_master(self):
        f = self.tab_master
        f.columnconfigure(0, weight=1)
        f.rowconfigure(2, weight=1)
        self._banner(f, "master", 0)

        bar = ttk.Frame(f)
        bar.grid(row=1, column=0, sticky="ew", pady=(10, 6))
        ttk.Label(bar, text="Search:").pack(side="left", padx=(0, 6))
        ttk.Entry(bar, textvariable=self.master_search, width=30).pack(side="left")
        ttk.Checkbutton(bar, text="Show the new rows too (preview)", variable=self.preview_var,
                        command=self.refresh_master_view).pack(side="left", padx=14)
        self._btn(bar, "Jump to end", self._master_jump_end, "Scroll to the last row.", "TButton")
        self._btn(bar, "Reload from disk", self.on_reload_master, "Read the master file again.", "TButton", padx=6)
        ttk.Label(bar, textvariable=self.master_count, style="Muted.TLabel").pack(side="right")

        cols = [("row", "Row", 70, "center", False), ("name", "Name  (الاسم)", 420, "e", True),
                ("reg", "Registry no.", 130, "center", False), ("serial", "Serial", 90, "center", False),
                ("cert", "Certificate no.", 130, "center", False)]
        frame, self.master_tree = make_tree(f, cols, height=16)
        frame.grid(row=2, column=0, sticky="nsew")
        self.master_tree.tag_configure("hdr", foreground=COLORS["muted"])
        self.master_tree.tag_configure("new", foreground=COLORS["accent"])
        self.master_tree.tag_configure("marker", foreground=COLORS["ok"])
        self._master_job = None

    def _debounce_master(self):
        if self._master_job is not None:
            self.after_cancel(self._master_job)
        self._master_job = self.after(250, self.refresh_master_view)

    def refresh_master_view(self):
        self._master_job = None
        s = self.session
        tree = self.master_tree
        tree.delete(*tree.get_children())
        if s.info is None:
            self.master_count.set("Load the files first (step 1).")
            return
        raw = self.master_search.get().strip()
        q = normalize_name(raw)
        digits = to_western_digits(raw)
        filtering = bool(raw)
        shown = 0
        for r, (a, b, c, d) in enumerate(s.info.snapshot, start=1):
            if a is None and b is None and c is None and d is None:
                continue
            is_hdr = isinstance(a, str) and a.strip() == HEADERS[0]
            name = "" if a is None else str(a)
            if filtering:
                if is_hdr:
                    continue
                hay = " ".join(str(x) for x in (b, c, d) if x is not None)
                if not ((q and q in normalize_name(name)) or (digits and digits in hay)):
                    continue
            tree.insert("", "end", tags=("hdr",) if is_hdr else (), values=(
                r, name, "" if b is None else b, "" if c is None else c, "" if d is None else d))
            shown += 1
        new_rows = 0
        if self.preview_var.get() and not filtering and s.groups and self._batch_active:
            base = s.info.last_serial + 1
            row = s.info.next_header_row
            tree.insert("", "end", tags=("marker",),
                        values=("▼", "New certificates will be written below this line", "", "", ""))
            for i, g in enumerate(s.groups):
                tree.insert("", "end", tags=("new",), values=(row, HEADERS[0], HEADERS[1], HEADERS[2], HEADERS[3]))
                row += 2
                for r in s.group_rows(i):
                    tree.insert("", "end", tags=("new",), values=(
                        row, r.name, "" if r.reg is None else r.reg, base + i,
                        "—" if g.cert_number is None else g.cert_number))
                    row += 1
                    new_rows += 1
                row += 1
        text = f"{shown} master row(s) shown"
        if new_rows:
            text += f"  ·  {new_rows} new row(s) in the preview"
        self.master_count.set(text)

    def _master_jump_end(self):
        kids = self.master_tree.get_children()
        if kids:
            self.master_tree.see(kids[-1])

    def on_reload_master(self):
        s = self.session
        path = str(s.master_path) if s.master_path else self.master_var.get().strip().strip('"')
        if not path:
            return
        sheet = s.info.sheet_name if s.info else None
        try:
            with self._busy("Reading the master workbook…"):
                s.load_master(path, sheet)
        except CertLedgerError as exc:
            self._error(exc)
            return
        self._update_tiles()
        self.refresh_master_view()
        self._say("Master reloaded from disk.")

    # ===================================================================== tabs / dialogs
    def _on_tab_changed(self, _e=None):
        tab = self.nb.index(self.nb.select())
        self._sync_stepper()
        if tab == TAB_CHECKS and self.session.info is not None:
            self.on_run_checks()
        elif tab == TAB_APPEND:
            self._refresh_append_tab()
        elif tab == TAB_MASTER:
            self.refresh_master_view()

    def _show_text_window(self, title: str, text: str, size: str = "720x580"):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.geometry(size)
        win.transient(self.root)
        txt = tk.Text(win, wrap="word", padx=18, pady=14, bg=COLORS["card"], fg=COLORS["text"], relief="flat",
                      font=self.fonts.base, highlightthickness=0)
        sb = ttk.Scrollbar(win, command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(fill="both", expand=True)
        txt.tag_configure("h", font=self.fonts.heading, foreground=COLORS["accent"], spacing1=12, spacing3=4)
        for line in text.splitlines():
            if line.startswith("## "):
                txt.insert("end", line[3:] + "\n", "h")
            else:
                txt.insert("end", line + "\n")
        txt.configure(state="disabled")
        self._center(win)

    def show_guide(self):
        self._show_text_window("CertLedger — quick guide", texts.GUIDE)

    def show_shortcuts(self):
        self._show_text_window("Keyboard shortcuts", texts.SHORTCUTS, "560x420")

    def show_check_glossary(self):
        lines = []
        for code, (title, meaning, fix) in texts.CHECK_HELP.items():
            lines.append(f"## {title}  ({code})")
            lines.append(meaning)
            lines.append("What to do: " + fix)
            lines.append("")
        self._show_text_window("What do the checks mean?", "\n".join(lines), "760x640")

    def show_about(self):
        messagebox.showinfo(
            "About CertLedger",
            f"CertLedger {__version__}\n\nAppends a confirmed staging workbook to the client's master workbook, "
            "with checks, backup, verification and undo.", parent=self.root)

    def on_close(self):
        for job in (self._filter_job, self._draft_job):
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self._filter_job = None
        self._draft_job = None
        self._save_draft_now()
        try:
            self.settings["geometry"] = f"{self.root.winfo_width()}x{self.root.winfo_height()}"
        except tk.TclError:
            pass
        save_settings(self.settings)
        self.root.destroy()


def main():
    root = tk.Tk()
    root.title(f"CertLedger {__version__}")
    settings = load_settings()
    w = min(1320, max(980, root.winfo_screenwidth() - 120))
    h = min(840, max(660, root.winfo_screenheight() - 120))
    root.geometry(settings.get("geometry") or f"{w}x{h}")
    root.minsize(980, 640)
    app = App(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
