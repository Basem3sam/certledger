"""GUI smoke test: skipped when Tkinter or a display is unavailable."""
import pytest

tk = pytest.importorskip("tkinter")


def test_gui_builds():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    try:
        from certledger.gui.app import App

        App(root)
        root.update_idletasks()
    finally:
        root.destroy()
