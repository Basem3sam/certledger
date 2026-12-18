from certledger.cli import main


def test_check_reports_errors_when_certs_missing(master, staging, capsys):
    rc = main(["check", "--staging", str(staging), "--master", str(master)])
    out = capsys.readouterr().out
    assert rc == 1 and "MISSING_CERT" in out


def test_check_ok_with_certs(master, staging, capsys):
    rc = main(["check", "--staging", str(staging), "--master", str(master), "--certs", "300001,300002"])
    assert rc == 0
    assert "0 error(s)" in capsys.readouterr().out


def test_wrong_number_of_certs(master, staging, capsys):
    rc = main(["check", "--staging", str(staging), "--master", str(master), "--certs", "1"])
    assert rc == 1
    assert "--certs has 1" in capsys.readouterr().err


def test_append_and_undo(master, staging, capsys):
    base = ["--staging", str(staging), "--master", str(master), "--certs", "300001,300002"]
    assert main(["append", *base]) == 0
    assert "Appended 2 group(s), 3 rows" in capsys.readouterr().out
    assert main(["undo", "--master", str(master)]) == 0


def test_warnings_need_flag(master, tmp_path, capsys):
    from conftest import make_staging

    s = make_staging(tmp_path / "w.xlsx", [[("كلمة", 5)]])  # one-word name -> warning
    base = ["--staging", str(s), "--master", str(master), "--certs", "300001"]
    assert main(["append", *base]) == 2
    assert main(["append", *base, "--allow-warnings"]) == 0


def test_missing_file_gives_clean_error(tmp_path, capsys):
    rc = main(["check", "--staging", str(tmp_path / "a.xlsx"), "--master", str(tmp_path / "b.xlsx")])
    assert rc == 1 and "Error:" in capsys.readouterr().err
