"""Theme tests: palette sanity (no display needed) and a live light/dark switch (skipped without a display)."""
import pytest

tk = pytest.importorskip("tkinter")

from certledger.gui import theme  # noqa: E402


def _lum(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_palettes_share_keys():
    assert theme.LIGHT.keys() == theme.DARK.keys()


def test_light_palette_values_are_unique():
    # retheme_widgets() maps colours by value, so two roles must not share one hex in the light palette
    values = [v.lower() for v in theme.LIGHT.values()]
    assert len(values) == len(set(values))


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("fg,bg", [
    ("text", "bg"), ("text", "card"), ("muted", "bg"), ("muted", "card"), ("muted", "heading"),
    ("on_primary", "primary"), ("on_primary", "primary_dark"), ("err", "err_bg"), ("warn", "warn_bg"),
    ("ok", "ok_bg"), ("info", "info_bg"), ("accent", "card"), ("accent", "header_bg"),
    ("tooltip_fg", "tooltip_bg"), ("header_muted", "header_bg"),
])
def test_text_contrast_is_at_least_aa(mode, fg, bg):
    p = theme.PALETTES[mode]
    assert _contrast(p[fg], p[bg]) >= 4.5


def test_set_mode_updates_colors_in_place():
    ref = theme.COLORS
    try:
        old = theme.set_mode("dark")
        assert theme.COLORS is ref and theme.current_mode() == "dark"
        assert theme.COLORS["bg"] == theme.DARK["bg"]
        assert old["bg"] == theme.LIGHT["bg"]
    finally:
        theme.set_mode("light")


def test_live_switch_recolours_widgets(tmp_path, monkeypatch):
    monkeypatch.setenv("CERTLEDGER_HOME", str(tmp_path / "home"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    try:
        from certledger.gui.app import App
        from certledger.settings import Settings

        app = App(root, settings=Settings(tmp_path / "s.json"))
        root.update_idletasks()
        assert str(app.stepper.cget("bg")).lower() == theme.LIGHT["header_bg"].lower()
        app.set_theme("dark")
        root.update_idletasks()
        assert theme.current_mode() == "dark"
        assert str(app.stepper.cget("bg")).lower() == theme.DARK["header_bg"].lower()
        assert str(root.cget("background")).lower() == theme.DARK["bg"].lower()
        assert app.settings.get("theme") == "dark"
        app.set_theme("light")
        assert str(app.stepper.cget("bg")).lower() == theme.LIGHT["header_bg"].lower()
    finally:
        theme.set_mode("light")
        root.destroy()
