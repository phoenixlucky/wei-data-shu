"""Tests for the analysis export helpers (CSV / JSON / Excel / dispatcher)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

try:
    import pandas as pd

    from wei_data_shu.analysis import write_any, write_csv, write_excel, write_json

    _ANALYSIS_OK = True
except ImportError:  # pragma: no cover - 依赖缺失时整体跳过
    _ANALYSIS_OK = False

try:
    from openpyxl import load_workbook

    _OPENPYXL_OK = True
except ImportError:  # pragma: no cover
    _OPENPYXL_OK = False

_SKIP_REASON = "analysis extras 未安装或不可用（pip install wei-data-shu[analysis]）"


def _frame():
    return pd.DataFrame({"渠道": ["电商", "门店"], "销售额": [12580, 9680]})


@unittest.skipUnless(_ANALYSIS_OK, _SKIP_REASON)
class TestWriteCsv(unittest.TestCase):
    def test_csv_is_written_with_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.csv"
            result = write_csv(_frame(), path)
            self.assertEqual(result, path)
            self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertIn("渠道", path.read_text(encoding="utf-8-sig"))

    def test_tsv_uses_tab_delimiter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.tsv"
            write_csv(_frame(), path)
            self.assertIn("\t", path.read_text(encoding="utf-8-sig"))

    def test_parent_directory_is_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "out.csv"
            write_csv(_frame(), path)
            self.assertTrue(path.is_file())


@unittest.skipUnless(_ANALYSIS_OK, _SKIP_REASON)
class TestWriteJson(unittest.TestCase):
    def test_records_keep_chinese_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.json"
            write_json(_frame(), path)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload[0]["渠道"], "电商")
            self.assertEqual(len(payload), 2)


@unittest.skipUnless(_ANALYSIS_OK and _OPENPYXL_OK, _SKIP_REASON)
class TestWriteExcel(unittest.TestCase):
    def test_single_sheet(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.xlsx"
            write_excel(_frame(), path, sheet_name="明细")
            self.assertEqual(load_workbook(path).sheetnames, ["明细"])

    def test_mapping_writes_multiple_sheets(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.xlsx"
            write_excel({"明细": _frame(), "汇总": _frame()}, path)
            self.assertEqual(load_workbook(path).sheetnames, ["明细", "汇总"])

    def test_long_sheet_name_is_truncated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.xlsx"
            write_excel({"x" * 40: _frame()}, path)
            self.assertEqual(len(load_workbook(path).sheetnames[0]), 31)


@unittest.skipUnless(_ANALYSIS_OK, _SKIP_REASON)
class TestWriteAny(unittest.TestCase):
    def test_dispatches_by_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("a.csv", "a.json"):
                with self.subTest(name=name):
                    self.assertTrue(write_any(_frame(), Path(tmp) / name).is_file())

    def test_excel_dispatch_requires_openpyxl(self):
        with tempfile.TemporaryDirectory() as tmp:
            if not _OPENPYXL_OK:
                with self.assertRaises(ImportError):
                    write_any(_frame(), Path(tmp) / "a.xlsx")
                return
            self.assertTrue(write_any(_frame(), Path(tmp) / "a.xlsx").is_file())

    def test_unsupported_suffix_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                write_any(_frame(), Path(tmp) / "a.pdf")


if __name__ == "__main__":
    unittest.main()
