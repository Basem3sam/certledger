"""Step 3: the checks, explained in plain words."""
from __future__ import annotations

import tkinter as tk
from collections import OrderedDict
from tkinter import ttk
from typing import Dict, List, Optional

from ..explain import SEVERITY_TEXT, explain
from ..models import ERROR, INFO, SEVERITY_ORDER, WARNING
from .helptext import PAGE_HELP
from .theme import C
from .widgets import HelpBanner, card, tip

ICON = {ERROR: "✖", WARNING: "⚠", INFO: "ⓘ"}
COLOR = {ERROR: (C["error"], C["error_bg"]), WARNING: (C["warn"], C["warn_bg"]), INFO: (C["info"], C["info_bg"])}


class ChecksPage(ttk.Frame):
    def __init__(self, parent, app) -> None:
        super().__init__(parent)
        self.app, self.F = app, app.F
        self.show = {ERROR: tk.BooleanVar(value=True), WARNING: tk.BooleanVar(value=True), INFO: tk.BooleanVar(value=False)}
        self._open: Dict[str, bool] = {}
        self._issue_by_iid: Dict[str, int] = {}
        self._build()

    def _build(self) -> None:
        F = self.F
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        self.banner = banner = HelpBanner(self, *PAGE_HELP[2], on_collapse=self.app.set_tips_collapsed)
        banner.apply_fonts(F)
        banner.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))

        bar = ttk.Frame(self)
        bar.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))
        self.chips: Dict[str, tk.Label] = {}
        for sev, word in ((ERROR, "errors"), (WARNING, "warnings"), (INFO, "notes")):
            fg, bg = COLOR[sev]
            lab = tk.Label(bar, text="", bg=bg, fg=fg, font=F["bold"], padx=12, pady=5)
            lab.pack(side="left", padx=(0, 8))
            self.chips[sev] = lab
        ttk.Label(bar, text="Show:").pack(side="left", padx=(12, 4))
        for sev, text in ((ERROR, "errors"), (WARNING, "warnings"), (INFO, "notes")):
            cb = ttk.Checkbutton(bar, text=text, variable=self.show[sev], command=self.refresh)
            cb.pack(side="left", padx=3)
        b = ttk.Button(bar, text="Re-run checks", style="Tool.TButton", command=lambda: self.app.run_checks_now())
        b.pack(side="right")
        tip(b, "Checks are re-run automatically after every change; this just forces it.")

        self.status = tk.Label(self, text="", font=F["bold"], anchor="w", padx=12, pady=8)
        self.status.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 6))

        self.split = split = ttk.PanedWindow(self, orient="vertical")
        split.grid(row=3, column=0, sticky="nsew", padx=16, pady=(0, 10))
        frame = ttk.Frame(split)
        split.add(frame, weight=3)
        self.tree = ttk.Treeview(frame, columns=("msg",), show="tree headings", selectmode="browse", height=10)
        self.tree.heading("#0", text="What was found  /  where", anchor="w")
        self.tree.heading("msg", text="Details", anchor="w")
        self.tree.column("#0", width=520, stretch=False)
        self.tree.column("msg", width=640, stretch=True)
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for sev, (fg, bg) in COLOR.items():
            self.tree.tag_configure("p" + sev, background=bg, foreground=fg, font=F["bold"])
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<<TreeviewOpen>>", lambda _e: self._remember(True))
        self.tree.bind("<<TreeviewClose>>", lambda _e: self._remember(False))
        self.tree.bind("<Double-1>", self._on_double)
        self.tree.bind("<Return>", lambda _e: self.go())

        d = self.detail = card(split, padx=14, pady=10)
        split.add(d, weight=1)
        d.columnconfigure(0, weight=1)
        self.d_title = tk.Label(d, text="", bg=C["card"], font=F["head"], anchor="w", justify="left")
        self.d_title.grid(row=0, column=0, sticky="ew")
        self.d_meaning = tk.Label(d, text="", bg=C["card"], anchor="w", justify="left")
        self.d_meaning.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.d_action = tk.Label(d, text="", bg=C["card"], fg=C["primary_dark"], font=F["bold"], anchor="w", justify="left")
        self.d_action.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        for lab in (self.d_title, self.d_meaning, self.d_action):
            lab.bind("<Configure>", lambda e, w=lab: w.configure(wraplength=max(200, e.width - 4)))
        self.d_extra = tk.Frame(d, bg=C["card"])
        self.d_extra.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        self.go_btn = ttk.Button(d, text="Go to this row  ▶", style="Primary.TButton", command=self.go)
        self.go_btn.grid(row=0, column=1, rowspan=4, padx=(12, 0))
        tip(self.go_btn, "Jump to the certificate and row in step 2 so you can fix it (or double-click the line).")
        self._clear_detail()

    # ------------------------------------------------------------------ data
    def on_show(self) -> None:
        self.refresh()
        self.after(60, self._fit_detail)

    def _fit_detail(self) -> None:
        """Keep the explanation card tall enough to be read in full; the user can still drag the divider."""
        try:
            self.update_idletasks()
            total = self.split.winfo_height()
            if total < 100:
                return
            need = self.detail.winfo_reqheight() + 6
            if total - self.split.sashpos(0) < need:
                self.split.sashpos(0, max(total - need, 90))
        except tk.TclError:
            pass

    def _remember(self, value: bool) -> None:
        sel = self.tree.focus()
        if sel.startswith("c:"):
            self._open[sel] = value

    def refresh(self) -> None:
        issues = self.app.issues
        counts = {ERROR: 0, WARNING: 0, INFO: 0}
        for i in issues:
            counts[i.severity] = counts.get(i.severity, 0) + 1
        for sev, word in ((ERROR, "errors"), (WARNING, "warnings"), (INFO, "notes")):
            self.chips[sev].configure(text=f"{ICON[sev]}  {counts[sev]} {word}")
        if not self.app.session.ready:
            self.status.configure(text="Load the files first (step 1).", bg=C["warn_bg"], fg=C["warn"])
        elif counts[ERROR]:
            self.status.configure(text=f"✖  {counts[ERROR]} error(s) must be fixed before you can save.",
                                  bg=C["error_bg"], fg=C["error"])
        elif counts[WARNING]:
            self.status.configure(text=f"⚠  No errors. {counts[WARNING]} warning(s) to review — saving is possible.",
                                  bg=C["warn_bg"], fg=C["warn"])
        else:
            self.status.configure(text="✔  Everything looks good. You can go on to Save.", bg=C["ok_bg"], fg=C["ok"])

        t = self.tree
        selected = t.focus()
        t.delete(*t.get_children())
        self._issue_by_iid.clear()
        by_code: "OrderedDict[str, List[int]]" = OrderedDict()
        order = sorted(range(len(issues)), key=lambda k: (SEVERITY_ORDER.get(issues[k].severity, 9),
                                                          issues[k].code, -1 if issues[k].group is None else issues[k].group,
                                                          -1 if issues[k].row is None else issues[k].row))
        for k in order:
            if self.show[issues[k].severity].get():
                by_code.setdefault(issues[k].code, []).append(k)
        for code, idxs in by_code.items():
            sev = issues[idxs[0]].severity
            pid = "c:" + code
            e = explain(code)
            t.insert("", "end", iid=pid, text=f"{ICON[sev]}  {e.title}", values=(f"{len(idxs)} found",),
                     tags=("p" + sev,), open=self._open.get(pid, sev == ERROR or len(idxs) <= 6))
            for k in idxs:
                iid = f"i:{k}"
                self._issue_by_iid[iid] = k
                t.insert(pid, "end", iid=iid, text=issues[k].where, values=(issues[k].short or issues[k].message,))
        if selected and t.exists(selected):
            t.selection_set(selected)
        else:
            self._clear_detail()

    # ------------------------------------------------------------------ detail / navigation
    def _clear_detail(self) -> None:
        self.d_title.configure(text="Select a line above to see what it means")
        self.d_meaning.configure(text="You will get a plain explanation and what to do about it.")
        self.d_action.configure(text="")
        self._show_extra(())
        self.go_btn.state(["disabled"])

    def _show_extra(self, extra) -> None:
        """Names are shown on their own lines so Arabic text is never mixed into an English sentence."""
        for w in self.d_extra.winfo_children():
            w.destroy()
        self.d_extra.columnconfigure(1, weight=1)
        for r, (label, value) in enumerate(extra):
            tk.Label(self.d_extra, text=label, bg=C["card"], fg=C["muted"], font=self.F["base"], width=14,
                     anchor="w").grid(row=r, column=0, sticky="w", pady=2)
            tk.Label(self.d_extra, text=value, bg="#F8FAFC", font=self.F["data"], anchor="e", padx=10, pady=3,
                     highlightbackground=C["border"], highlightthickness=1).grid(row=r, column=1, sticky="ew", pady=2)

    def _selected_issue(self):
        sel = self.tree.selection()
        if sel and sel[0] in self._issue_by_iid:
            return self.app.issues[self._issue_by_iid[sel[0]]]
        return None

    def _on_select(self, _e=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        issue = self._selected_issue()
        code = issue.code if issue else iid[2:]
        e = explain(code)
        sev = issue.severity if issue else next((i.severity for i in self.app.issues if i.code == code), INFO)
        self.d_title.configure(text=f"{ICON[sev]}  {e.title}", fg=COLOR[sev][0])
        self.d_meaning.configure(text=f"{e.meaning}\n({SEVERITY_TEXT[sev]})")
        self.d_action.configure(text=f"What to do: {e.action}")
        self._show_extra(issue.extra if issue else ())
        self.after(30, self._fit_detail)
        if issue and issue.group is not None:
            self.go_btn.state(["!disabled"])
        else:
            self.go_btn.state(["disabled"])

    def _on_double(self, event) -> None:
        if self.tree.identify_row(event.y) in self._issue_by_iid:
            self.go()

    def go(self) -> None:
        issue = self._selected_issue()
        if issue is not None and issue.group is not None:
            self.app.go_to_issue(issue)
