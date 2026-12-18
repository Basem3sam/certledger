"""Optional check against the real master. Set CERTLEDGER_REAL_MASTER=/path/to/2026.xlsm."""
import os
import shutil
import zipfile

import pytest

REAL = os.environ.get("CERTLEDGER_REAL_MASTER")
pytestmark = pytest.mark.skipif(not REAL, reason="CERTLEDGER_REAL_MASTER not set")


def test_real_master_append_keeps_macros(tmp_path):
    from certledger.grouping import build_plan
    from certledger.master_inspector import inspect_master
    from certledger.models import Block, GroupSpec, Row
    from certledger.writer import append_plan

    copy = tmp_path / os.path.basename(REAL)
    shutil.copy2(REAL, copy)
    info = inspect_master(copy)
    block = Block(0, [Row("شركة اختبار الجديدة", 999999, 1)], 1)
    plan = build_plan([block], [GroupSpec([0], 999001)], info.last_serial + 1)
    append_plan(plan, info, write_log=False, backup_dir=tmp_path / "bk")
    if info.has_vba:
        with zipfile.ZipFile(copy) as z:
            assert "xl/vbaProject.bin" in z.namelist()
