"""Tests for read_url (0.14.0): format inference, encodings, error handling."""

from __future__ import annotations

import io
import unittest
from unittest.mock import patch

import requests

try:
    import pandas as pd

    from wei_data_shu.analysis import read_url

    _ANALYSIS_OK = True
except ImportError:  # pragma: no cover
    _ANALYSIS_OK = False

try:
    import openpyxl  # noqa: F401

    _OPENPYXL_OK = True
except ImportError:  # pragma: no cover
    _OPENPYXL_OK = False

_SKIP_REASON = "analysis extras 未安装或不可用（pip install wei-data-shu[analysis]）"


class _FakeResponse:
    def __init__(self, content: bytes = b"", content_type: str = "", status_code: int = 200):
        self.content = content
        self.headers = {"Content-Type": content_type}
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")


@unittest.skipUnless(_ANALYSIS_OK, _SKIP_REASON)
class TestReadUrlFormats(unittest.TestCase):
    def test_csv_by_url_suffix(self):
        response = _FakeResponse(b"a,b\n1,2\n3,4\n", "text/plain")
        with patch("requests.get", return_value=response):
            frame = read_url("https://example.com/data.csv")
        self.assertEqual(list(frame.columns), ["a", "b"])
        self.assertEqual(len(frame), 2)

    def test_json_by_content_type(self):
        response = _FakeResponse(b'[{"a": 1}, {"a": 2}]', "application/json")
        with patch("requests.get", return_value=response):
            frame = read_url("https://example.com/api", params={"page": 1})
        self.assertEqual(frame["a"].tolist(), [1, 2])

    def test_tsv_by_content_type(self):
        response = _FakeResponse(b"a\tb\n1\t2\n", "text/tab-separated-values")
        with patch("requests.get", return_value=response):
            frame = read_url("https://example.com/export")
        self.assertEqual(list(frame.columns), ["a", "b"])

    def test_explicit_format_overrides_url(self):
        response = _FakeResponse(b'[{"a": 1}]', "text/html")
        with patch("requests.get", return_value=response):
            frame = read_url("https://example.com/download", format="json")
        self.assertEqual(frame["a"].tolist(), [1])

    def test_unknown_format_raises_with_hint(self):
        response = _FakeResponse(b"whatever", "application/octet-stream")
        with patch("requests.get", return_value=response):
            with self.assertRaises(ValueError) as ctx:
                read_url("https://example.com/download")
        self.assertIn("format=", str(ctx.exception))

    def test_invalid_format_argument_raises(self):
        with self.assertRaises(ValueError):
            read_url("https://example.com/x", format="xml")

    @unittest.skipUnless(_OPENPYXL_OK, "openpyxl 未安装")
    def test_xlsx_by_suffix(self):
        buffer = io.BytesIO()
        pd.DataFrame({"a": [1, 2]}).to_excel(buffer, index=False)
        response = _FakeResponse(buffer.getvalue(), "application/octet-stream")
        with patch("requests.get", return_value=response):
            frame = read_url("https://example.com/export.xlsx")
        self.assertEqual(frame["a"].tolist(), [1, 2])


@unittest.skipUnless(_ANALYSIS_OK, _SKIP_REASON)
class TestReadUrlBehaviour(unittest.TestCase):
    def test_gbk_content_is_decoded(self):
        response = _FakeResponse("名称,值\n中文,1\n".encode("gbk"), "text/csv")
        with patch("requests.get", return_value=response):
            frame = read_url("https://example.com/data.csv")
        self.assertEqual(frame["名称"].tolist(), ["中文"])

    def test_explicit_encoding_is_used(self):
        response = _FakeResponse("名称\n中文\n".encode("gbk"), "text/csv")
        with patch("requests.get", return_value=response):
            frame = read_url("https://example.com/data.csv", encoding="gbk")
        self.assertEqual(frame["名称"].tolist(), ["中文"])

    def test_request_arguments_are_forwarded(self):
        response = _FakeResponse(b"a\n1\n", "text/csv")
        with patch("requests.get", return_value=response) as mocked:
            read_url(
                "https://example.com/data.csv",
                params={"q": "x"},
                headers={"Authorization": "token"},
                timeout=3.0,
            )
        kwargs = mocked.call_args.kwargs
        self.assertEqual(kwargs["params"], {"q": "x"})
        self.assertEqual(kwargs["timeout"], 3.0)
        self.assertEqual(kwargs["headers"]["Authorization"], "token")
        self.assertIn("User-Agent", kwargs["headers"])

    def test_http_error_raises_value_error(self):
        response = _FakeResponse(b"", "text/plain", status_code=500)
        with patch("requests.get", return_value=response):
            with self.assertRaises(ValueError) as ctx:
                read_url("https://example.com/data.csv")
        self.assertIn("下载失败", str(ctx.exception))

    def test_connection_error_raises_value_error(self):
        with patch("requests.get", side_effect=requests.exceptions.ConnectionError("down")):
            with self.assertRaises(ValueError) as ctx:
                read_url("https://example.com/data.csv")
        self.assertIn("下载失败", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
