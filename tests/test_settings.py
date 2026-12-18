"""Settings file and auto-saved drafts."""
from certledger import settings as st


def test_settings_roundtrip_dict_and_method_style(tmp_path, monkeypatch):
    monkeypatch.setenv("CERTLEDGER_HOME", str(tmp_path))
    s = st.load_settings()
    s["geometry"] = "1000x700"
    s.set("export_dir", "x")
    s.add_recent("recent_master", "a.xlsx")
    st.save_settings(s)
    s2 = st.load_settings()
    assert s2["geometry"] == "1000x700" and s2.get("export_dir") == "x"
    assert s2.recent("recent_master") == ["a.xlsx"] and "geometry" in s2


def test_draft_save_load_delete(tmp_path, monkeypatch):
    monkeypatch.setenv("CERTLEDGER_HOME", str(tmp_path))
    assert st.load_draft("abc") is None
    assert st.save_draft("abc", {"name": "شركة"}) is True
    data, mtime = st.load_draft("abc")
    assert data == {"name": "شركة"} and mtime > 0
    st.delete_draft("abc")
    assert st.load_draft("abc") is None
    st.delete_draft("abc")                       # deleting twice is fine


def test_damaged_draft_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("CERTLEDGER_HOME", str(tmp_path))
    st.save_draft("k", {"a": 1})
    (tmp_path / "drafts" / "k.json").write_text("{not json", encoding="utf-8")
    assert st.load_draft("k") is None
