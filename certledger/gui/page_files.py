"""Step 1: choose the staging file and the master workbook."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ..errors import CertLedgerError
from ..files import is_open_in_excel
from .helptext import PAGE_HELP
from .theme import C
from .widgets import HelpBanner, card, tip


class FilesPage(ttk.Frame):
    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app = app
        F = app.F
        self.staging_var = tk.StringVar(value=app.settings.get("last_staging", ""))
        self.master_var = tk.StringVar(value=app.settings.get("last_master", ""))
        self.suggest_var = tk.BooleanVar(value=app.settings.get("auto_suggest", True))
        self.columnconfigure(0, weight=1)

        self.banner = HelpBanner(self, *PAGE_HELP[0], on_collapse=app.set_tips_collapsed)
        self.banner.apply_fonts(F)
        self.banner.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))

        self._file_card(1, "Staging file", "The Excel made from the scanned PDFs (name + registry number, optional "
                        "certificate number in column D).", self.staging_var, "last_staging_list", self._browse_staging)
        self._file_card(2, "Master workbook", "Your main file, for example 2026.xlsm. It is not changed until step 4, "
                        "and a backup is made first.", self.master_var, "last_master_list", self._browse_master)

        bar = ttk.Frame(self)
        bar.grid(row=3, column=0, sticky="ew", padx=16, pady=10)
        self.load_btn = ttk.Button(bar, text="Load files  (Ctrl+L)", style="Primary.TButton", command=self.on_load)
        self.load_btn.pack(side="left")
        tip(self.load_btn, "Reads both files. Nothing is written or changed.")
        cb = ttk.Checkbutton(bar, text="Group the PDF pages into certificates automatically (recommended)",
                             variable=self.suggest_var)
        cb.pack(side="left", padx=16)
        tip(cb, "A full PDF page continues on the next page, a short page ends the certificate. "
                "You can always review and change the result in step 2.")
        self.result = ttk.Frame(self)
        self.result.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 12))
        self.result.columnconfigure((0, 1), weight=1, uniform="r")
        self.rowconfigure(5, weight=1)

    # ------------------------------------------------------------------ build helpers
    def _file_card(self, row, title, hint, var, recent_key, browse) -> None:
        F = self.app.F
        c = card(self)
        c.grid(row=row, column=0, sticky="ew", padx=16, pady=4)
        c.columnconfigure(0, weight=1)
        tk.Label(c, text=title, bg=C["card"], font=F["head"], anchor="w").grid(row=0, column=0, columnspan=2, sticky="w")
        tk.Label(c, text=hint, bg=C["card"], fg=C["muted"], font=F["small"], anchor="w", justify="left",
                 wraplength=900).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 6))
        combo = ttk.Combobox(c, textvariable=var, values=self.app.settings.recent(recent_key), font=F["base"])
        combo.grid(row=2, column=0, sticky="ew")
        ttk.Button(c, text="Browse…", command=browse).grid(row=2, column=1, padx=(8, 0))

    # ------------------------------------------------------------------ actions
    def on_show(self) -> None:
        pass

    def _browse_staging(self) -> None:
        path = filedialog.askopenfilename(
            title="Staging file", initialdir=self._start_dir(self.staging_var),
            filetypes=[("Excel", "*.xlsx *.xlsm"), ("All files", "*.*")])
        if path:
            self.staging_var.set(path)

    def _browse_master(self) -> None:
        path = filedialog.askopenfilename(
            title="Master file", initialdir=self._start_dir(self.master_var),
            filetypes=[("Excel", "*.xlsm *.xlsx"), ("All files", "*.*")])
        if path:
            self.master_var.set(path)

    @staticmethod
    def _start_dir(var):
        p = Path(var.get().strip()) if var.get().strip() else None
        return str(p.parent) if p and p.parent.exists() else None

    def on_load(self) -> None:
        s = self.app.session
        if s.ready and s.dirty and not messagebox.askyesno(
                "CertLedger", "You have unsaved changes in step 2.\nLoading again will discard them. Continue?"):
            return
        staging, master = self.staging_var.get().strip(), self.master_var.get().strip()
        if not staging or not master:
            self.app.set_status("Choose both files first.", "warn")
            messagebox.showinfo("CertLedger", "Please choose the staging file and the master workbook first.")
            return
        try:
            with self.app.busy("Reading the files…"):
                info = s.load_master(master)
                blocks = s.load_staging(staging)
                if self.suggest_var.get():
                    s.suggest_grouping()
                s.mark_clean()
        except CertLedgerError as exc:
            self.app.set_status(str(exc), "error")
            messagebox.showerror("CertLedger", str(exc))
            return
        st = self.app.settings
        st.add_recent("last_staging_list", staging)
        st.add_recent("last_master_list", master)
        st.set("last_staging", staging)
        st.set("last_master", master)
        st.set("auto_suggest", bool(self.suggest_var.get()))
        st.save()
        self._show_summary(info, blocks)
        self.app.changed(reset_view=True)
        self.app.set_status(f"Loaded {len(blocks)} PDF page(s). Arrange the certificates next.", "ok")
        self.app.show_step(1)

    def _show_summary(self, info, blocks) -> None:
        for w in self.result.winfo_children():
            w.destroy()
        F = self.app.F
        rows = sum(len(b.rows) for b in blocks)
        hints = sum(1 for b in blocks if b.cert_hint is not None)

        def box(col, title, lines):
            c = card(self.result)
            c.grid(row=0, column=col, sticky="nsew", padx=(0, 8) if col == 0 else (8, 0))
            tk.Label(c, text=title, bg=C["card"], font=F["head"], anchor="w").pack(anchor="w", pady=(0, 6))
            for label, value in lines:
                line = tk.Frame(c, bg=C["card"])
                line.pack(fill="x", pady=1)
                tk.Label(line, text=label, bg=C["card"], fg=C["muted"], font=F["base"], anchor="w").pack(side="left")
                tk.Label(line, text=value, bg=C["card"], font=F["bold"], anchor="e").pack(side="right")

        box(0, "Master workbook", [
            ("Certificate groups", str(info.group_count)),
            ("Serial: last used → next", f"{info.last_serial} → {info.last_serial + 1}"),
            ("Last certificate number", "-" if info.last_cert is None else str(info.last_cert)),
            ("Last used row", str(info.last_used_row)),
            ("Macros", "found, will be kept" if info.has_vba else "none"),
        ])
        box(1, "Staging file", [
            ("PDF pages", str(len(blocks))),
            ("Rows (companies)", str(rows)),
            ("Certificate numbers already in the file", str(hints)),
        ])
        if is_open_in_excel(info.path):
            tk.Label(self.result, text="⚠  The master looks open in Excel. Close it before saving.", bg=C["warn_bg"],
                     fg=C["warn"], font=F["bold"], padx=10, pady=6, anchor="w").grid(
                row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))

    def clear_summary(self) -> None:
        for w in self.result.winfo_children():
            w.destroy()
