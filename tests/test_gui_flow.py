"""GUI flow tests (run only when Tk and a display are available, e.g. under xvfb-run)."""
import tkinter as tk
from tkinter import messagebox

import pytest

from certledger.settings import Settings

pytest.importorskip("tkinter")

_T = [10_000]


def fire(widget, seq, **kw):
    """Generate an event with a fresh timestamp (otherwise two clicks count as a double-click)."""
    _T[0] += 2000
    widget.event_generate(seq, time=_T[0], **kw)
    widget.update()


@pytest.fixture
def app(master, staging, tmp_path, monkeypatch):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    monkeypatch.setenv("CERTLEDGER_HOME", str(tmp_path / "home"))
    for name in ("showinfo", "showwarning"):
        monkeypatch.setattr(messagebox, name, lambda *a, **k: None)
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    shown = []
    monkeypatch.setattr(messagebox, "showerror", lambda *a, **k: shown.append(a))
    from certledger.gui.app import App

    root.geometry("1300x860+0+0")
    a = App(root, settings=Settings(tmp_path / "s.json"))
    a.pack(fill="both", expand=True)
    a.errors_shown = shown
    a.master_var.set(str(master))
    a.staging_var.set(str(staging))
    a.on_load()
    root.update()
    yield a
    try:
        root.destroy()
    except tk.TclError:
        pass


def center(tree, iid):
    x, y, w, h = tree.bbox(iid)
    return x + w // 2, y + h // 2


def test_load_shows_certificates_and_rows(app):
    assert len(app.group_tree.get_children()) == len(app.session.groups) == 2
    app.group_tree.selection_set("0")
    app.update()
    assert len(app.rows_tree.get_children()) == len(app.session.group_rows(0))


def test_inline_edit_of_registry_number(app):
    app.group_tree.selection_set("0")
    app.update()
    app._edit_row_cell("1", "#3")
    app.update()
    entry = [c for c in app.rows_tree.winfo_children() if c.winfo_class() == "TEntry"][0]
    entry.delete(0, "end")
    entry.insert(0, "٧٧٧٧")                                   # Arabic-Indic digits
    fire(entry, "<Return>")
    assert app.session.group_rows(0)[1].reg == 7777 and app.session.dirty


def test_drag_row_to_another_certificate_and_undo(app):
    s = app.session
    app.group_tree.selection_set("0")
    app.update()
    before0, before1 = len(s.group_rows(0)), len(s.group_rows(1))
    rx, ry = center(app.rows_tree, "0")
    gt = app.group_tree
    gx, gy = center(gt, "1")
    fire(app.rows_tree, "<ButtonPress-1>", x=rx, y=ry)
    fire(app.rows_tree, "<B1-Motion>", x=rx, y=ry + 12)
    app.rows_tree.event_generate("<ButtonRelease-1>", x=rx, y=ry, time=_T[0] + 2000,
                                 rootx=gt.winfo_rootx() + gx, rooty=gt.winfo_rooty() + gy)
    app.update()
    assert (len(s.group_rows(0)), len(s.group_rows(1))) == (before0 - 1, before1 + 1)
    assert s.undo_edit()
    assert (len(s.group_rows(0)), len(s.group_rows(1))) == (before0, before1)


def test_drag_reorders_certificates(app):
    s = app.session
    first = [s.group_rows(i)[0].name for i in range(2)]
    gt = app.group_tree
    a, b = center(gt, "0"), center(gt, "1")
    fire(gt, "<ButtonPress-1>", x=a[0], y=a[1])
    fire(gt, "<B1-Motion>", x=a[0], y=a[1] + 10)
    fire(gt, "<ButtonRelease-1>", x=b[0], y=b[1])
    assert [s.group_rows(i)[0].name for i in range(2)] == first[::-1]


def test_search_filters_certificates(app):
    app.search_var.set("الندى")
    app._apply_search()
    assert app._match == {1: {0}}
    app._clear_search()
    assert app._match is None


def test_new_certificate_checks_and_export(app, tmp_path):
    s = app.session
    app.on_new_group()
    assert len(s.groups) == 3
    new = next(i for i in range(3) if s.group_rows(i) == [])          # inserted after the selected one
    s.add_row(new, "شركة الشروق الجديدة", "٩٠٠١")
    s.set_certs_bulk(" ".join(str(300001 + i) for i in range(len(s.groups))))
    app.nb.select(2)
    app.on_run_checks()
    assert not any(i.severity == "error" for i in app._all_issues), app._all_issues
    app.mode_var.set("export")
    app.export_dir_var.set(str(tmp_path / "out"))
    res = s.export_xlsx(str(tmp_path / "out"))
    assert res.groups_added == 3 and res.rows_added == 4
    assert list((tmp_path / "out").glob("*.xlsx"))


def test_draft_autosave_and_resume(app, master, staging, tmp_path, monkeypatch):
    from certledger.gui.app import App

    s = app.session
    s.update_row(0, 0, name="شركة معدلة جدا")
    app._save_draft_now()
    assert app.draft_var.get().startswith("Draft auto-saved")

    root2 = tk.Tk()
    try:
        b = App(root2, settings=Settings(tmp_path / "s2.json"))
        b.master_var.set(str(master))
        b.staging_var.set(str(staging))
        b.on_load()                                           # askyesno -> True: resume
        assert b.session.group_rows(0)[0].name == "شركة معدلة جدا"
    finally:
        root2.destroy()
