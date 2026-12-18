"""Step 4: save (append to the master, or export a new .xlsx) and undo."""
from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from ..config import EXPORT_DIRNAME
from ..errors import CertLedgerError
from ..models import ERROR, WARNING
from .helptext import PAGE_HELP
from .theme import C
from .widgets import HelpBanner, card, tip


def open_folder(path) -> None:
    p = Path(path)
    folder = p if p.is_dir() else p.parent
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
    except OSError:
        pass


class SavePage(ttk.Frame):
    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app, self.s, self.F = app, app.session, app.F
        self.mode_var = tk.StringVar(value="master")
        self.export_dir_var = tk.StringVar(value=app.settings.get("export_dir", ""))
        self.review_var = tk.BooleanVar(value=False)
        self.where_var = tk.StringVar()
        self.last_output: Optional[Path] = None
        self._build()
        self.export_dir_var.trace_add("write", lambda *_: self._refresh_where())

    def _build(self) -> None:
        F = self.F
        self.columnconfigure(0, weight=1)
        self.rowconfigure(6, weight=1)
        self.banner = HelpBanner(self, *PAGE_HELP[3], on_collapse=self.app.set_tips_collapsed)
        self.banner.apply_fonts(F)
        self.banner.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))

        self.summary = card(self)
        self.summary.grid(row=1, column=0, sticky="ew", padx=16, pady=6)
        self.sum_title = tk.Label(self.summary, text="", bg=C["card"], font=F["head"], anchor="w")
        self.sum_title.pack(fill="x")
        self.sum_text = tk.Label(self.summary, text="", bg=C["card"], justify="left", anchor="w")
        self.sum_text.pack(fill="x", pady=(4, 0))

        self.state_box = tk.Frame(self)
        self.state_box.grid(row=2, column=0, sticky="ew", padx=16, pady=6)
        self.state_label = tk.Label(self.state_box, text="", font=F["bold"], anchor="w", justify="left", padx=12, pady=8)
        self.state_label.pack(side="left", fill="x", expand=True)
        self.state_btn = ttk.Button(self.state_box, text="Go to checks", style="Tool.TButton",
                                    command=lambda: self.app.show_step(2))
        self.state_btn.pack(side="right", padx=8)
        self.review_cb = ttk.Checkbutton(self, text="I have reviewed the warnings and want to continue",
                                         variable=self.review_var, command=self._update_buttons)
        self.review_cb.grid(row=3, column=0, sticky="w", padx=20)

        out = card(self)
        out.grid(row=4, column=0, sticky="ew", padx=16, pady=6)
        out.columnconfigure(1, weight=1)
        tk.Label(out, text="Where should the result go?", bg=C["card"], font=F["head"], anchor="w").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 4))
        r1 = ttk.Radiobutton(out, text="Append to the master file", variable=self.mode_var, value="master",
                             style="Card.TRadiobutton", command=self._refresh_where)
        r1.grid(row=1, column=0, columnspan=3, sticky="w")
        tk.Label(out, text="A timestamped backup is made first, the result is verified, then it replaces the master. Macros are kept.",
                 bg=C["card"], fg=C["muted"], font=F["small"], anchor="w").grid(row=2, column=0, columnspan=3, sticky="w", padx=22)
        r2 = ttk.Radiobutton(out, text="Export as a new .xlsx file", variable=self.mode_var, value="export",
                             style="Card.TRadiobutton", command=self._refresh_where)
        r2.grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))
        tk.Label(out, text="The master is not touched. The new file has all old rows plus the new ones (no macros).",
                 bg=C["card"], fg=C["muted"], font=F["small"], anchor="w").grid(row=4, column=0, columnspan=3, sticky="w", padx=22)
        tk.Label(out, text="Export folder:", bg=C["card"]).grid(row=5, column=0, sticky="w", padx=(22, 6), pady=(6, 0))
        ttk.Entry(out, textvariable=self.export_dir_var).grid(row=5, column=1, sticky="ew", pady=(6, 0))
        ttk.Button(out, text="Browse…", command=self._browse_export).grid(row=5, column=2, padx=(8, 0), pady=(6, 0))
        tk.Label(out, textvariable=self.where_var, bg=C["card"], fg=C["primary_dark"], font=F["small"], anchor="w",
                 justify="left", wraplength=900).grid(row=6, column=0, columnspan=3, sticky="w", padx=22, pady=(6, 0))

        bar = ttk.Frame(self)
        bar.grid(row=5, column=0, sticky="w", padx=16, pady=8)
        self.save_btn = ttk.Button(bar, text="Save", style="Primary.TButton", command=self.on_save)
        self.save_btn.pack(side="left")
        self.undo_btn = ttk.Button(bar, text="Undo last append", command=self.on_undo_append)
        self.undo_btn.pack(side="left", padx=8)
        tip(self.undo_btn, "Restores the master from the backup made by the last append (refused if the file was changed afterwards).")
        self.open_btn = ttk.Button(bar, text="Open folder", command=lambda: self.last_output and open_folder(self.last_output))
        self.next_btn = ttk.Button(bar, text="Start next batch", command=self.on_next_batch)

        self.log_box = tk.Text(self, height=8, state="disabled", font=F["small"], relief="solid", bd=1, bg="#FFFFFF")
        self.log_box.grid(row=6, column=0, sticky="nsew", padx=16, pady=(0, 10))

    # ------------------------------------------------------------------ helpers
    def log(self, text: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{datetime.now():%H:%M:%S}] {text}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _counts(self):
        e = sum(1 for i in self.app.issues if i.severity == ERROR)
        w = sum(1 for i in self.app.issues if i.severity == WARNING)
        return e, w

    def _export_target(self) -> str:
        chosen = self.export_dir_var.get().strip()
        if chosen:
            return str(Path(chosen) / "<master name>_export_<date-time>.xlsx")
        master = self.s.master_path or Path(self.app.files.master_var.get().strip() or ".")
        return str(Path(master).parent / EXPORT_DIRNAME / "<master name>_export_<date-time>.xlsx")

    def _refresh_where(self) -> None:
        if self.mode_var.get() == "export":
            self.where_var.set("A new file will be saved to:  " + self._export_target())
        else:
            m = self.s.master_path
            self.where_var.set(f"The master will be updated:  {m}" if m else "")
        self.save_btn.configure(text="Export new .xlsx" if self.mode_var.get() == "export" else "Append to master")

    def _browse_export(self) -> None:
        path = filedialog.askdirectory(title="Export folder")
        if path:
            self.export_dir_var.set(path)
            self.mode_var.set("export")

    def _set_state(self, text: str, kind: str, show_btn: bool) -> None:
        fg, bg = {"error": (C["error"], C["error_bg"]), "warn": (C["warn"], C["warn_bg"]),
                  "ok": (C["ok"], C["ok_bg"]), "info": (C["info"], C["info_bg"])}[kind]
        self.state_box.configure(bg=bg)
        self.state_label.configure(text=text, bg=bg, fg=fg)
        if show_btn:
            self.state_btn.pack(side="right", padx=8)
        else:
            self.state_btn.pack_forget()

    # ------------------------------------------------------------------ refresh
    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        self._refresh_where()
        if not self.s.ready:
            self.sum_title.configure(text="Nothing to save yet")
            self.sum_text.configure(text="Load the staging and master files in step 1.")
            self._set_state("No data loaded.", "info", False)
            self.review_cb.grid_remove()
        else:
            try:
                plan = self.s.build_plan()
                first, last = plan.start_serial, plan.groups[-1].serial if plan.groups else plan.start_serial
                self.sum_title.configure(text=f"{len(plan.groups)} certificate(s), {plan.total_rows} rows ready")
                self.sum_text.configure(
                    text=f"Serials {first} to {last}, written after row {self.s.info.last_used_row} of "
                         f"“{self.s.info.path.name}”.")
            except CertLedgerError as exc:
                self.sum_title.configure(text="The grouping needs attention")
                self.sum_text.configure(text=str(exc))
            e, w = self._counts()
            if e:
                self._set_state(f"✖  {e} error(s) must be fixed before saving.", "error", True)
            elif w:
                self._set_state(f"⚠  No errors, but {w} warning(s). Review them in step 3, then tick the box below.", "warn", True)
            else:
                self._set_state("✔  All checks passed. Ready to save.", "ok", False)
            if w and not e:
                self.review_cb.grid()
            else:
                self.review_cb.grid_remove()
                self.review_var.set(False)
        self._update_buttons()

    def _update_buttons(self) -> None:
        e, w = self._counts()
        ok = self.s.ready and e == 0 and (w == 0 or self.review_var.get())
        self.save_btn.state(["!disabled"] if ok else ["disabled"])
        has_master = bool(self.s.master_path or self.app.files.master_var.get().strip())
        self.undo_btn.state(["!disabled"] if has_master else ["disabled"])

    # ------------------------------------------------------------------ actions
    def on_save(self) -> None:
        export = self.mode_var.get() == "export"
        e, w = self._counts()
        if export:
            ask = f"Export a new .xlsx file to:\n{self._export_target()}\n\nThe master is not changed. Continue?"
        else:
            ask = "Append to the master file now?\n\nA backup is made first and the result is verified before it replaces the master."
        if w:
            ask = f"There are {w} warning(s) that you chose to accept.\n\n" + ask
        if not messagebox.askyesno("Please confirm", ask, parent=self):
            return
        try:
            with self.app.busy("Saving and verifying…"):
                if export:
                    folder = self.export_dir_var.get().strip() or None
                    result = self.s.export_xlsx(folder)
                else:
                    result = self.s.append()
        except CertLedgerError as exc:
            self.app.set_status(str(exc), "error")
            self.log(f"Failed: {exc}")
            messagebox.showerror("CertLedger", str(exc), parent=self)
            return
        self.app.settings.set("export_dir", self.export_dir_var.get().strip())
        self.app.settings.save()
        self.log(f"{'Exported' if export else 'Appended'} {result.groups_added} certificate(s), {result.rows_added} rows "
                 f"(rows {result.first_row}–{result.last_row}, last serial {result.last_serial}).")
        if result.backup_path:
            self.log(f"Backup: {result.backup_path}")
        self.log(f"Saved: {result.output_path}")
        self.last_output = Path(result.output_path)
        self.app.files.clear_summary()
        self.app.changed(reset_view=True)
        self.refresh()
        self._set_state("✔  Done. The file was saved and verified.", "ok", False)
        self.sum_title.configure(text="Saved")
        self.sum_text.configure(text=str(result.output_path))
        self.open_btn.pack(side="left", padx=(0, 8))
        self.next_btn.pack(side="left")
        self.app.set_status("Saved and verified.", "ok")
        messagebox.showinfo("Done", ("Export" if export else "Append") + " finished and verified.\n\n" + str(result.output_path), parent=self)

    def on_undo_append(self) -> None:
        if not self.s.master_path:
            path = self.app.files.master_var.get().strip()
            if not path:
                messagebox.showinfo("Undo", "Choose the master file first (step 1).", parent=self)
                return
            self.s.master_path = Path(path)
        if not messagebox.askyesno("Undo last append", "Restore the master from the backup made by the last append?\n\n"
                                   "Rows added by that append will be removed.", parent=self):
            return
        try:
            entry = self.s.undo()
        except CertLedgerError as exc:
            self.app.set_status(str(exc), "error")
            messagebox.showerror("CertLedger", str(exc), parent=self)
            return
        self.log(f"Undid append {entry.get('id')} ({entry.get('rows_added')} rows).")
        self.app.set_status("The master was restored from the backup.", "ok")
        self.app.changed(reset_view=True)
        messagebox.showinfo("Undo", "The master was restored.", parent=self)

    def on_next_batch(self) -> None:
        self.open_btn.pack_forget()
        self.next_btn.pack_forget()
        self.app.show_step(0)
        self.app.set_status("Choose the next staging file.", "info")
