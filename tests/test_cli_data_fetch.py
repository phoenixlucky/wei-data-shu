"""Tests for the `data fetch` CLI command (0.14.0)."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from wei_data_shu.cli import main

try:
    import pandas as pd

    _PANDAS_OK = True
except ImportError:  # pragma: no cover
    _PANDAS_OK = False

_SKIP_REASON = "analysis extras 未安装或不可用（pip install wei-data-shu[analysis]）"


def _run(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


@unittest.skipUnless(_PANDAS_OK, _SKIP_REASON)
class TestDataFetch(unittest.TestCase):
    def test_fetch_writes_file(self):
        frame = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "out.csv"
            with patch("wei_data_shu.analysis.io.read_url", return_value=frame) as mocked:
                code, output, _ = _run(
                    ["data", "fetch", "https://example.com/data.csv", "-o", str(target), "--timeout", "2"]
                )
            self.assertEqual(code, 0)
            self.assertIn("已生成", output)
            self.assertTrue(target.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertEqual(mocked.call_args.kwargs["timeout"], 2.0)

    def test_fetch_reports_download_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch(
                "wei_data_shu.analysis.io.read_url",
                side_effect=ValueError("下载失败: https://example.com/x: 500"),
            ):
                code, output, _ = _run(["data", "fetch", "https://example.com/x", "-o", str(Path(tmp) / "out.csv")])
        self.assertEqual(code, 1)
        self.assertIn("拉取失败", output)

    def test_fetch_rejects_unsupported_output(self):
        frame = pd.DataFrame({"a": [1]})
        with tempfile.TemporaryDirectory() as tmp:
            with patch("wei_data_shu.analysis.io.read_url", return_value=frame):
                code, output, _ = _run(["data", "fetch", "https://example.com/x", "-o", str(Path(tmp) / "out.pdf")])
        self.assertEqual(code, 1)
        self.assertIn("拉取失败", output)


if __name__ == "__main__":
    unittest.main()
