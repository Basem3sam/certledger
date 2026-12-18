"""Step 2: arrange certificates and edit rows."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import List, Optional

from ..errors import CertLedgerError
from ..models import ERROR, WARNING
from .helptext import PAGE_HELP
from .theme import C
from .widgets import CellEditor, HelpBanner, card, tip


def make_tree(parent, columns, height=12, selectmode="browse", show="headings"):
    """columns: list of (id, title, width, anchor, stretch). Returns (frame, tree)."""
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show=show, selectmode=selectmode, height=height)
    for cid, title, width, anchor, stretch in columns:
        tree.heading(cid, text=title, anchor="center")
        tree.column(cid, width=width, anchor=anchor, stretch=stretch, minwidth=36)
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return frame, tree


def center_dialog(win: tk.Toplevel, parent: tk.Misc) -> None:
    win.update_idletasks()
    top = parent.winfo_toplevel()
    x = top.winfo_rootx() + (top.winfo_width() - win.winfo_width()) // 2
    y = top.winfo_rooty() + (top.winfo_height() - win.winfo_height()) // 3
    win.geometry(f"+{max(x, 0)}+{max(y, 0)}")


class CertsPage(ttk.Frame):
    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app, self.s, self.F = app, app.session, app.F
        self.cert_var = tk.StringVar()
        self.search_var = tk.StringVar()
        self.search_info = tk.StringVar()
        self.summary_var = tk.StringVar()
        self.rows_title = tk.StringVar(value="Rows")
        self.row_issue_var = tk.StringVar()
        self._shown_group: Optional[int] = None
        self._hits: List[tuple] = []
        self._hit_pos = -1
        self._last_query = ""
        self._build()

    # ================================================================== build
    def _build(self) -> None:
        F = self.F
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        self.banner = HelpBanner(self, *PAGE_HELP[1], on_collapse=self.app.set_tips_collapsed)
        self.banner.apply_fonts(F)
        self.banner.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))

        top = ttk.Frame(self)
        top.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        self.undo_btn = ttk.Button(top, text="↶ Undo", style="Tool.TButton", command=self.on_undo)
        self.undo_btn.pack(side="left")
        tip(self.undo_btn, "Undo your last change (Ctrl+Z).")
        self.redo_btn = ttk.Button(top, text="↷ Redo", style="Tool.TButton", command=self.on_redo)
        self.redo_btn.pack(side="left", padx=(4, 12))
        tip(self.redo_btn, "Redo (Ctrl+Y).")
        b = ttk.Button(top, text="Suggest grouping", style="Tool.TButton", command=self.on_suggest)
        b.pack(side="left")
        tip(b, "Join PDF pages into certificates automatically: a full page continues on the next page, "
               "a short page ends the certificate. Replaces the current grouping (undo is possible).")
        b = ttk.Button(top, text="Paste numbers…", style="Tool.TButton", command=self.on_paste)
        b.pack(side="left", padx=4)
        tip(b, "Paste one certificate number per line, in the same order as the list. They are assigned in one go.")
        b = ttk.Button(top, text="Start over", style="Tool.TButton", command=self.on_reset)
        b.pack(side="left")
        tip(b, "Discard all changes and go back to one certificate per PDF page.")

        b = ttk.Button(top, text="Next issue ▶", style="Tool.TButton", command=self.app.next_issue)
        b.pack(side="left", padx=(12, 0))
        tip(b, "Jump to the next error or warning (F8). Errors come first.")
        right = ttk.Frame(top)
        right.pack(side="right")
        ttk.Label(right, text="Find:").pack(side="left")
        self.search_entry = ttk.Entry(right, textvariable=self.search_var, width=16)
        self.search_entry.pack(side="left", padx=4)
        tip(self.search_entry, "Search names, registry numbers and certificate numbers (Ctrl+F).")
        pb = ttk.Button(right, text="◀", style="Tool.TButton", command=lambda: self.search(-1))
        pb.pack(side="left", padx=(0, 2))
        nb = ttk.Button(right, text="▶", style="Tool.TButton", command=lambda: self.search(+1))
        nb.pack(side="left")
        tip(nb, "Next match (Enter)")
        tip(pb, "Previous match (Shift+Enter)")
        ttk.Label(right, textvariable=self.search_info, style="Muted.TLabel").pack(side="left", padx=(8, 0))
        self.search_entry.bind("<Return>", lambda _e: self.search(+1))
        self.search_entry.bind("<Shift-Return>", lambda _e: self.search(-1))
        self.search_entry.bind("<KeyRelease>", self._on_search_typing)

        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 4))
        panes.add(self._build_left(panes), weight=1)
        panes.add(self._build_right(panes), weight=1)

        foot = ttk.Frame(self)
        foot.grid(row=3, column=0, sticky="ew", padx=18, pady=(2, 8))
        ttk.Label(foot, textvariable=self.summary_var, style="Muted.TLabel").pack(side="left")
        ttk.Label(foot, text="Double-click to edit  •  Enter ↓  •  Tab →  •  Esc cancels",
                  style="Muted.TLabel").pack(side="right")

    def _tool(self, parent, text, cmd, tooltip, style="Tool.TButton"):
        b = ttk.Button(parent, text=text, style=style, command=cmd)
        b.pack(side="left", padx=(0, 4))
        tip(b, tooltip)
        return b

    def _build_left(self, parent) -> tk.Frame:
        F = self.F
        c = card(parent, padx=10, pady=10)
        tk.Label(c, text="Certificates", bg=C["card"], font=F["head"],
                 anchor="w").pack(fill="x")
        bar = tk.Frame(c, bg=C["card"])
        bar.pack(fill="x", pady=6)
        self._tool(bar, "+ Add", self.on_add_group, "Add a new empty certificate after the selected one (Ctrl+N).")
        self._tool(bar, "Delete", self.on_delete_group, "Delete the selected certificate with all its rows (undo is possible).", "Danger.TButton")
        self._tool(bar, "▲", lambda: self.on_move_group(-1), "Move the certificate up (Alt+↑). Serial numbers follow the order.")
        self._tool(bar, "▼", lambda: self.on_move_group(+1), "Move the certificate down (Alt+↓). Serial numbers follow the order.")
        self._tool(bar, "Merge ↓", self.on_merge, "Join the selected certificate with the one below it (same certificate over two pages).")

        cols = [
            ("n", "#", 40, "center", False),
            ("serial", "Serial", 70, "center", False),
            ("cert", "Cert. no.", 96, "center", False),
            ("rows", "Rows", 56, "center", False),
            ("first", "First name", 140, "e", True),
            ("status", "Status", 80, "center", False),
        ]
        frame, self.group_tree = make_tree(c, cols, height=12)
        frame.pack(fill="both", expand=True)
        t = self.group_tree
        for tag, bg, fg in (("err", C["error_bg"], C["text"]), ("warn", C["warn_bg"], C["text"]), ("ok", "#FFFFFF", C["text"])):
            t.tag_configure(tag, background=bg, foreground=fg)
        t.bind("<<TreeviewSelect>>", self._on_group_select)
        t.bind("<Alt-Up>", lambda _e: self.on_move_group(-1) or "break")
        t.bind("<Alt-Down>", lambda _e: self.on_move_group(+1) or "break")
        t.bind("<Delete>", lambda _e: self.on_delete_group())
        t.bind("<Button-3>", self._group_menu)
        t.bind("<Button-2>", self._group_menu)

        entry_row = tk.Frame(c, bg=C["card"])
        entry_row.pack(fill="x", pady=(8, 0))
        tk.Label(entry_row, text="Certificate number:", bg=C["card"], font=F["bold"]).pack(side="left")
        self.cert_entry = ttk.Entry(entry_row, textvariable=self.cert_var, width=14, font=F["data"])
        self.cert_entry.pack(side="left", padx=6)
        self.cert_entry.bind("<Return>", lambda _e: self.on_apply_cert())
        b = ttk.Button(entry_row, text="Set  ⏎", style="Tool.TButton", command=self.on_apply_cert)
        b.pack(side="left")
        tip(self.cert_entry, "Type the number printed on the certificate (Arabic-Indic digits are fine) and press Enter. "
                             "The next certificate is selected automatically.")
        tk.Label(c, text="Enter saves the number and jumps to the next certificate.", bg=C["card"],
                 fg=C["muted"], font=F["small"], anchor="w").pack(fill="x", pady=(4, 0))
        return c

    def _build_right(self, parent) -> tk.Frame:
        F = self.F
        c = card(parent, padx=10, pady=10)
        tk.Label(c, textvariable=self.rows_title, bg=C["card"], font=F["head"], anchor="w").pack(fill="x")
        bar = tk.Frame(c, bg=C["card"])
        bar.pack(fill="x", pady=6)
        self._tool(bar, "+ Row", self.on_add_row, "Add a row below the selected one (Insert), then type the name and registry number.")
        self._tool(bar, "Delete", self.on_delete_rows, "Delete the selected rows (Delete). Undo is possible.", "Danger.TButton")
        self._tool(bar, "▲", lambda: self.on_move_rows(-1), "Move the selected rows up (Alt+↑).")
        self._tool(bar, "▼", lambda: self.on_move_rows(+1), "Move the selected rows down (Alt+↓).")
        self._tool(bar, "Split", self.on_split_here, "Start a NEW certificate at the selected row: this row and everything below it move to a new certificate.")
        self._tool(bar, "Move to…", self.on_move_to, "Move the selected rows to another certificate.")

        cols = [
            ("n", "#", 46, "center", False),
            ("name", "Name", 300, "e", True),
            ("reg", "Registry no.", 130, "center", False),
            ("src", "From", 96, "center", False),
            ("flag", "", 44, "center", False),
        ]
        frame, self.rows_tree = make_tree(c, cols, height=12, selectmode="extended")
        frame.pack(fill="both", expand=True)
        t = self.rows_tree
        t.tag_configure("err", background=C["error_bg"])
        t.tag_configure("warn", background=C["warn_bg"])
        t.tag_configure("new", background=C["info_bg"])
        t.bind("<<TreeviewSelect>>", self._on_row_select)
        t.bind("<Double-1>", self._on_row_dbl)
        t.bind("<F2>", lambda _e: self._edit_selected("name"))
        t.bind("<Delete>", lambda _e: self.on_delete_rows())
        t.bind("<Insert>", lambda _e: self.on_add_row())
        t.bind("<Alt-Up>", lambda _e: self.on_move_rows(-1) or "break")
        t.bind("<Alt-Down>", lambda _e: self.on_move_rows(+1) or "break")
        t.bind("<Button-3>", self._row_menu)
        t.bind("<Button-2>", self._row_menu)
        self.editor = CellEditor(t, {"name": "right", "reg": "center"}, F["data"], self._commit_cell, self._move_editor)

        tk.Label(c, textvariable=self.row_issue_var, bg=C["card"], fg=C["warn"], font=F["small"], anchor="w",
                 justify="left", wraplength=560).pack(fill="x", pady=(6, 0))
        return c

    # ================================================================== helpers
    def _gi(self) -> Optional[int]:
        sel = self.group_tree.selection()
        return int(sel[0]) if sel else None

    def _ris(self) -> List[int]:
        return sorted(int(i) for i in self.rows_tree.selection())

    def _fail(self, exc: Exception) -> None:
        self.app.set_status(str(exc), "error")
        messagebox.showerror("CertLedger", str(exc), parent=self)

    def _hint(self, text: str) -> None:
        self.app.set_status(text, "warn")

    def _changed(self) -> None:
        self.app.changed()

    def _first_name(self, i: int) -> str:
        rows = self.s.group_rows(i)
        return rows[0].name if rows else ""

    def _badge(self, i: int):
        sev = self.app.group_sev.get(i, {})
        e, w = sev.get(ERROR, 0), sev.get(WARNING, 0)
        if e:
            return f"✖ {e}", "err"
        if w:
            return f"⚠ {w}", "warn"
        return "✔", "ok"

    def _group_values(self, i: int):
        g = self.s.groups[i]
        status, tag = self._badge(i)
        cert = "" if g.cert_number is None else g.cert_number
        rows = self.s.group_rows(i)
        return (i + 1, self.s.info.last_serial + 1 + i, cert, len(rows), rows[0].name if rows else "", status), tag

    # ================================================================== refresh
    def on_show(self) -> None:
        self.refresh_groups()
        self._update_buttons()

    def refresh_groups(self, select: Optional[int] = None, rows: Optional[List[int]] = None) -> None:
        t = self.group_tree
        keep = select if select is not None else self._gi()
        t.delete(*t.get_children())
        self._shown_group = None
        if not self.s.ready:
            self.rows_tree.delete(*self.rows_tree.get_children())
            self.rows_title.set("Rows")
            self.summary_var.set("")
            return
        for i in range(len(self.s.groups)):
            values, tag = self._group_values(i)
            t.insert("", "end", iid=str(i), values=values, tags=(tag,))
        if self.s.groups:
            pick = keep if keep is not None and 0 <= keep < len(self.s.groups) else 0
            t.selection_set(str(pick))
            t.focus(str(pick))
            t.see(str(pick))
            self.refresh_rows(select_rows=rows)
        else:
            self.rows_tree.delete(*self.rows_tree.get_children())
            self.rows_title.set("Rows  (no certificates — press “+ Add”)")
        self._refresh_summary()
        self._update_buttons()

    def refresh_badges(self) -> None:
        """Update warning/error marks only (called after every automatic check)."""
        t = self.group_tree
        for iid in t.get_children():
            i = int(iid)
            if i >= len(self.s.groups):
                continue
            values, tag = self._group_values(i)
            t.item(iid, values=values, tags=(tag,))
        gi = self._gi()
        if gi is not None and self._shown_group == gi:
            self._paint_row_flags(gi)
            self._show_row_issue_text()
        self._refresh_summary()

    def refresh_rows(self, select_rows: Optional[List[int]] = None) -> None:
        gi = self._gi()
        t = self.rows_tree
        self.editor.cancel()
        t.delete(*t.get_children())
        self._shown_group = gi
        if gi is None or gi >= len(self.s.groups):
            self.rows_title.set("Rows")
            return
        g = self.s.groups[gi]
        for n, r in enumerate(self.s.group_rows(gi)):
            src = f"row {r.staging_row}" if r.staging_row else "added"
            t.insert("", "end", iid=str(n), values=(n + 1, r.name, "" if r.reg is None else r.reg, src, ""))
        self._paint_row_flags(gi)
        serial = self.s.info.last_serial + 1 + gi
        pages = self.s.group_pages(gi)
        page_text = f", PDF page{'s' if len(pages) != 1 else ''} {', '.join(str(p) for p in pages)}" if pages else ""
        self.rows_title.set(f"Certificate #{gi + 1}   (serial {serial}, {len(self.s.group_rows(gi))} rows{page_text})")
        self.cert_var.set("" if g.cert_number is None else str(g.cert_number))
        if select_rows:
            valid = [str(k) for k in select_rows if t.exists(str(k))]
            if valid:
                t.selection_set(valid)
                t.see(valid[0])
        self._show_row_issue_text()

    def _paint_row_flags(self, gi: int) -> None:
        t = self.rows_tree
        for iid in t.get_children():
            sev = self.app.row_sev.get((gi, int(iid)))
            manual = t.set(iid, "src") == "added"
            tags = ("err",) if sev == ERROR else ("warn",) if sev == WARNING else ("new",) if manual else ()
            t.item(iid, tags=tags)
            t.set(iid, "flag", "✖" if sev == ERROR else "⚠" if sev == WARNING else "")

    def _show_row_issue_text(self) -> None:
        gi, ris = self._gi(), self._ris()
        if gi is None or not ris:
            self.row_issue_var.set("")
            return
        msgs = [(i.short or i.message) for i in self.app.issues if i.group == gi and i.row == ris[0]]
        self.row_issue_var.set("\n".join(msgs[:3]) if msgs else "")

    def _refresh_summary(self) -> None:
        if not self.s.ready or not self.s.groups:
            self.summary_var.set("")
            return
        n = len(self.s.groups)
        rows = sum(len(self.s.group_rows(i)) for i in range(n))
        first = self.s.info.last_serial + 1
        missing = sum(1 for g in self.s.groups if g.cert_number is None)
        text = f"{n} certificates · {rows} rows · serials {first}–{first + n - 1}"
        text += f" · {missing} without a certificate number" if missing else " · all certificate numbers filled"
        self.summary_var.set(text)

    def _update_buttons(self) -> None:
        self.undo_btn.state(["!disabled"] if self.s.can_undo_edit else ["disabled"])
        self.redo_btn.state(["!disabled"] if self.s.can_redo_edit else ["disabled"])

    def select(self, gi: int, ri: Optional[int] = None) -> None:
        """Show certificate gi and highlight row ri (used by search and by 'Go to row')."""
        if not 0 <= gi < len(self.s.groups):
            return
        t = self.group_tree
        if not t.exists(str(gi)):
            self.refresh_groups(select=gi)
        t.selection_set(str(gi))
        t.focus(str(gi))
        t.see(str(gi))
        if self._shown_group != gi:
            self.refresh_rows()
        if ri is not None and self.rows_tree.exists(str(ri)):
            self.rows_tree.selection_set(str(ri))
            self.rows_tree.focus(str(ri))
            self.rows_tree.see(str(ri))
        self._show_row_issue_text()

    # ================================================================== selection events
    def _on_group_select(self, _e=None) -> None:
        gi = self._gi()
        if gi is None or gi == self._shown_group:
            return
        self.refresh_rows()

    def _on_row_select(self, _e=None) -> None:
        self._show_row_issue_text()

    # ================================================================== certificate actions
    def on_add_group(self) -> None:
        gi = self._gi()
        new = self.s.add_group(None if gi is None else gi + 1)
        self.refresh_groups(select=new)
        self._changed()
        self.cert_entry.focus_set()
        self.app.set_status("New certificate added. Type its number, then add or edit its rows.", "ok")

    def on_delete_group(self) -> None:
        gi = self._gi()
        if gi is None:
            return
        n = len(self.s.group_rows(gi))
        if not messagebox.askyesno("Delete certificate", f"Delete certificate #{gi + 1} with its {n} row(s)?\n\n"
                                   "You can bring it back with Undo (Ctrl+Z).", parent=self):
            return
        try:
            self.s.delete_group(gi)
        except CertLedgerError as exc:
            return self._fail(exc)
        self.refresh_groups(select=min(gi, len(self.s.groups) - 1))
        self._changed()
        self.app.set_status(f"Certificate #{gi + 1} deleted. Ctrl+Z brings it back.", "ok")

    def on_move_group(self, delta: int) -> None:
        gi = self._gi()
        if gi is None:
            return
        try:
            new = self.s.move_group(gi, delta)
        except CertLedgerError as exc:
            return self._fail(exc)
        if new != gi:
            self.refresh_groups(select=new)
            self._changed()
            self.app.set_status("Moved. Serial numbers follow the new order.", "info")

    def on_merge(self) -> None:
        gi = self._gi()
        if gi is None:
            return
        if gi >= len(self.s.groups) - 1:
            return self._hint("This is the last certificate, there is nothing below it to merge with.")
        try:
            self.s.merge_with_next(gi)
        except CertLedgerError as exc:
            return self._fail(exc)
        self.refresh_groups(select=gi)
        self._changed()

    def on_apply_cert(self) -> None:
        gi = self._gi()
        if gi is None:
            return
        try:
            self.s.set_cert(gi, self.cert_var.get())
        except ValueError as exc:
            self.app.set_status(str(exc), "error")
            self.cert_entry.focus_set()
            self.cert_entry.select_range(0, "end")
            return
        nxt = min(gi + 1, len(self.s.groups) - 1)
        self.refresh_groups(select=nxt)
        self._changed()
        self.cert_entry.focus_set()
        self.cert_entry.select_range(0, "end")

    def on_suggest(self) -> None:
        if not self.s.blocks:
            return
        warn = "\n\nThis will also discard your hand edits to rows." if self.s.has_edits else ""
        if not messagebox.askyesno(
                "Suggest grouping",
                "Join the PDF pages into certificates automatically: a full page continues on the next page, "
                "a short page ends the certificate.\n\nThis replaces the current grouping; you can undo it "
                f"with Ctrl+Z.{warn}\n\nContinue?", parent=self):
            return
        try:
            count = self.s.suggest_grouping()
        except CertLedgerError as exc:
            return self._fail(exc)
        self.refresh_groups(select=0)
        self._changed()
        self.app.set_status(f"{count} certificate group(s) suggested. Please review them.", "ok")

    def on_reset(self) -> None:
        if not self.s.blocks:
            return
        if not messagebox.askyesno("Start over", "Discard all changes and go back to one certificate per PDF page?\n\n"
                                   "You can undo this with Ctrl+Z.", parent=self):
            return
        self.s.reset_grouping()
        self.refresh_groups(select=0)
        self._changed()

    def on_paste(self) -> None:
        if not self.s.groups:
            return
        need = len(self.s.groups)
        win = tk.Toplevel(self)
        win.title("Paste certificate numbers")
        win.transient(self.winfo_toplevel())
        win.configure(bg=C["bg"], padx=16, pady=14)
        tk.Label(win, text=f"Paste {need} certificate number(s)", bg=C["bg"], font=self.F["head"]).pack(anchor="w")
        tk.Label(win, text="One per line, in the same order as the certificate list (first line = certificate #1).\n"
                           "Spaces, commas and new lines all work. Arabic-Indic digits are fine.",
                 bg=C["bg"], fg=C["muted"], justify="left", font=self.F["small"]).pack(anchor="w", pady=(2, 8))
        box = tk.Text(win, width=36, height=14, font=self.F["data"], relief="solid", bd=1)
        box.pack(fill="both", expand=True)
        info = tk.StringVar()
        lab = tk.Label(win, textvariable=info, bg=C["bg"], font=self.F["bold"], anchor="w")
        lab.pack(fill="x", pady=(6, 0))
        btn = ttk.Button(win, text="Apply", style="Primary.TButton")

        def count_now(_e=None):
            import re
            n = len([t for t in re.split(r"[\s,;\u060c]+", box.get("1.0", "end")) if t])
            ok = n == need
            info.set(f"{n} of {need} numbers" + ("  ✔" if ok else ""))
            lab.configure(fg=C["ok"] if ok else C["warn"])
            btn.state(["!disabled"] if ok else ["disabled"])

        def apply():
            try:
                self.s.set_certs_bulk(box.get("1.0", "end"))
            except ValueError as exc:
                messagebox.showerror("CertLedger", str(exc), parent=win)
                return
            win.destroy()
            self.refresh_groups()
            self._changed()
            self.app.set_status(f"{need} certificate numbers set.", "ok")

        btn.configure(command=apply)
        btn.pack(anchor="e", pady=(10, 0))
        box.bind("<KeyRelease>", count_now)
        box.bind("<<Paste>>", lambda _e: win.after(50, count_now))
        count_now()
        center_dialog(win, self)
        win.grab_set()
        box.focus_set()

    # ================================================================== row actions
    def on_add_row(self) -> None:
        gi = self._gi()
        if gi is None:
            return self._hint("Select or add a certificate first.")
        ris = self._ris()
        new = self.s.add_row(gi, None if not ris else ris[-1] + 1)
        self.refresh_groups(select=gi, rows=[new])
        self._changed()
        self.rows_tree.selection_set(str(new))
        self.editor.start(str(new), "name")

    def on_delete_rows(self) -> None:
        gi, ris = self._gi(), self._ris()
        if gi is None or not ris:
            return self._hint("Select the row(s) to delete first.")
        self.editor.cancel()
        self.s.delete_rows(gi, ris)
        keep = min(ris[0], max(len(self.s.group_rows(gi)) - 1, 0))
        self.refresh_groups(select=gi, rows=[keep])
        self._changed()
        self.app.set_status(f"{len(ris)} row(s) deleted. Ctrl+Z brings them back.", "ok")

    def on_move_rows(self, delta: int) -> None:
        gi, ris = self._gi(), self._ris()
        if gi is None or not ris:
            return
        self.editor.cancel()
        new = self.s.move_rows(gi, ris, delta)
        if new != ris:
            self.refresh_groups(select=gi, rows=new)
            self._changed()

    def on_split_here(self) -> None:
        gi, ris = self._gi(), self._ris()
        if gi is None or not ris:
            return self._hint("Click the row where the NEW certificate should start, then press Split here.")
        try:
            self.s.split_at_row(gi, ris[0])
        except CertLedgerError as exc:
            return self._fail(exc)
        self.refresh_groups(select=gi + 1)
        self._changed()
        self.cert_entry.focus_set()
        self.app.set_status("Split done. Type the certificate number of the new certificate.", "ok")

    def on_move_to(self) -> None:
        gi, ris = self._gi(), self._ris()
        if gi is None or not ris:
            return self._hint("Select the row(s) to move first.")
        if len(self.s.groups) < 2:
            return self._hint("There is no other certificate to move to.")
        win = tk.Toplevel(self)
        win.title("Move rows")
        win.transient(self.winfo_toplevel())
        win.configure(bg=C["bg"], padx=16, pady=14)
        tk.Label(win, text=f"Move {len(ris)} row(s) to which certificate?", bg=C["bg"], font=self.F["head"]).pack(anchor="w")
        frame, tree = make_tree(win, [("n", "#", 40, "center", False), ("cert", "Cert. no.", 100, "center", False),
                                      ("first", "First name", 280, "e", True)], height=10)
        frame.pack(fill="both", expand=True, pady=8)
        for i in range(len(self.s.groups)):
            if i == gi:
                continue
            g = self.s.groups[i]
            tree.insert("", "end", iid=str(i), values=(i + 1, g.cert_number or "", self._first_name(i)))

        def ok(_e=None):
            sel = tree.selection()
            if not sel:
                return
            target = int(sel[0])
            win.destroy()
            moved = self.s.move_rows_to_group(gi, ris, target)
            self.refresh_groups(select=target, rows=list(range(len(self.s.group_rows(target)) - moved,
                                                               len(self.s.group_rows(target)))))
            self._changed()
            self.app.set_status(f"{moved} row(s) moved to certificate #{target + 1} (added at its end).", "ok")

        tree.bind("<Double-1>", ok)
        ttk.Button(win, text="Move", style="Primary.TButton", command=ok).pack(anchor="e")
        center_dialog(win, self)
        win.grab_set()

    # ================================================================== cell editing
    def _on_row_dbl(self, event) -> None:
        t = self.rows_tree
        if t.identify_region(event.x, event.y) != "cell":
            return
        iid = t.identify_row(event.y)
        cols = t["columns"]
        col = cols[int(t.identify_column(event.x)[1:]) - 1]
        if iid:
            t.selection_set(iid)
            self.editor.start(iid, col)

    def _edit_selected(self, col: str) -> None:
        ris = self._ris()
        if ris:
            self.editor.start(str(ris[0]), col)

    def _commit_cell(self, iid: str, col: str, text: str) -> bool:
        gi = self._gi()
        if gi is None:
            return False
        ri = int(iid)
        try:
            if col == "name":
                changed = self.s.edit_row(gi, ri, name=text)
            else:
                changed = self.s.edit_row(gi, ri, reg_text=text)
        except CertLedgerError as exc:
            self._fail(exc)
            return False
        row = self.s.group_rows(gi)[ri]
        self.rows_tree.item(iid, values=(ri + 1, row.name, "" if row.reg is None else row.reg,
                                         self.rows_tree.set(iid, "src"), self.rows_tree.set(iid, "flag")))
        if ri == 0:
            self.group_tree.set(str(gi), "first", row.name)
        if changed:
            self._changed()
        return changed

    def _move_editor(self, iid: str, col: str, move: str) -> None:
        t = self.rows_tree
        n = int(iid)
        if move == "down":
            target, tcol = n + 1, col
        elif col == "name":
            target, tcol = n, "reg"
        else:
            target, tcol = n + 1, "name"
        if t.exists(str(target)):
            t.selection_set(str(target))
            t.focus(str(target))
            self.editor.start(str(target), tcol)

    # ================================================================== search
    def focus_search(self) -> None:
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")

    def _on_search_typing(self, event) -> None:
        if event.keysym in ("Return", "KP_Enter", "Shift_L", "Shift_R"):
            return
        self._hits, self._hit_pos, self._last_query = [], -1, ""
        self.search_info.set("")

    def search(self, direction: int = 1) -> None:
        q = self.search_var.get().strip()
        if not q:
            self.search_info.set("")
            return
        if q != self._last_query:
            self._hits, self._hit_pos, self._last_query = self.s.find(q), -1, q
        if not self._hits:
            self.search_info.set("No match")
            return
        self._hit_pos = (self._hit_pos + direction) % len(self._hits)
        gi, ri = self._hits[self._hit_pos]
        self.select(gi, ri)
        self.search_info.set(f"{self._hit_pos + 1} of {len(self._hits)}")

    # ================================================================== undo / redo
    def on_undo(self) -> None:
        if self.s.undo_edit():
            self.refresh_groups()
            self._changed()
            self.app.set_status("Undone.", "info")

    def on_redo(self) -> None:
        if self.s.redo_edit():
            self.refresh_groups()
            self._changed()
            self.app.set_status("Redone.", "info")

    # ================================================================== context menus
    def _group_menu(self, event) -> None:
        iid = self.group_tree.identify_row(event.y)
        if iid:
            self.group_tree.selection_set(iid)
            self._on_group_select()
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Add certificate after this one", command=self.on_add_group)
        m.add_command(label="Merge with next", command=self.on_merge)
        m.add_separator()
        m.add_command(label="Move up", command=lambda: self.on_move_group(-1))
        m.add_command(label="Move down", command=lambda: self.on_move_group(+1))
        m.add_separator()
        m.add_command(label="Delete certificate", command=self.on_delete_group)
        m.tk_popup(event.x_root, event.y_root)

    def _row_menu(self, event) -> None:
        t = self.rows_tree
        iid = t.identify_row(event.y)
        if iid and iid not in t.selection():
            t.selection_set(iid)
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Edit name", command=lambda: self._edit_selected("name"))
        m.add_command(label="Edit registry number", command=lambda: self._edit_selected("reg"))
        m.add_separator()
        m.add_command(label="Add row below", command=self.on_add_row)
        m.add_command(label="Delete row(s)", command=self.on_delete_rows)
        m.add_separator()
        m.add_command(label="Move up", command=lambda: self.on_move_rows(-1))
        m.add_command(label="Move down", command=lambda: self.on_move_rows(+1))
        m.add_command(label="Split here (new certificate)", command=self.on_split_here)
        m.add_command(label="Move to another certificate…", command=self.on_move_to)
        m.tk_popup(event.x_root, event.y_root)
