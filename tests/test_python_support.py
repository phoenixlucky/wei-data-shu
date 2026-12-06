"""Guard rails for the declared Python support range.

这些断言不测行为，只防止「代码说支持 3.15，打包元数据或 CI 忘了跟上」这类漂移。
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_SUPPORTED_MINORS = (10, 11, 12, 13, 14, 15)


class TestDeclaredPythonSupport(unittest.TestCase):
    def test_pyproject_declares_each_supported_minor(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('requires-python = ">=3.10"', text)
        for minor in _SUPPORTED_MINORS:
            with self.subTest(minor=minor):
                self.assertIn(f'"Programming Language :: Python :: 3.{minor}"', text)

    def test_ci_matrix_runs_each_supported_minor(self):
        text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        matrix = re.search(r"python-version:\s*\[(?P<versions>[^\]]+)\]", text)
        self.assertIsNotNone(matrix, "CI 中未找到 python-version 矩阵")
        versions = {item.strip().strip('"') for item in matrix.group("versions").split(",")}
        for minor in _SUPPORTED_MINORS:
            with self.subTest(minor=minor):
                self.assertIn(f"3.{minor}", versions)

    def test_ci_allows_prereleases_for_new_versions(self):
        text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("allow-prereleases: true", text)


if __name__ == "__main__":
    unittest.main()
