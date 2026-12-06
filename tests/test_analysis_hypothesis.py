"""Tests for hypothesis tests (0.17.0)."""

from __future__ import annotations

import sys
import unittest
from unittest.mock import patch

try:
    import numpy as np
    import pandas as pd
    import scipy  # noqa: F401

    from wei_data_shu.analysis import anova, chi_square, normality_test, t_test

    _STATS_OK = True
except ImportError:  # pragma: no cover
    _STATS_OK = False

_SKIP_REASON = "stats extras 未安装或不可用（pip install wei-data-shu[stats]）"


def _frame():
    return pd.DataFrame(
        {
            "组": ["A"] * 20 + ["B"] * 20,
            "值": list(range(20)) + [value + 10 for value in range(20)],
            "类别": (["x", "y"] * 10) + (["x", "y"] * 10),
        }
    )


@unittest.skipUnless(_STATS_OK, _SKIP_REASON)
class TestTTest(unittest.TestCase):
    def test_two_groups_are_compared(self):
        result = t_test(_frame(), "值", "组")
        self.assertEqual(result["检验"], "独立样本 t 检验")
        self.assertEqual(result["分组"], ["A", "B"])
        self.assertLess(result["p值"], 0.05)
        self.assertTrue(result["显著"])

    def test_welch_variant_is_labelled(self):
        result = t_test(_frame(), "值", "组", equal_var=False)
        self.assertEqual(result["检验"], "Welch t 检验")

    def test_three_groups_raise(self):
        frame = pd.DataFrame({"组": ["A", "B", "C", "A", "B", "C"], "值": [1, 2, 3, 4, 5, 6]})
        with self.assertRaises(ValueError):
            t_test(frame, "值", "组")

    def test_non_numeric_value_raises(self):
        with self.assertRaises(ValueError):
            t_test(_frame(), "类别", "组")

    def test_unknown_column_raises(self):
        with self.assertRaises(KeyError):
            t_test(_frame(), "不存在", "组")


@unittest.skipUnless(_STATS_OK, _SKIP_REASON)
class TestChiSquare(unittest.TestCase):
    def test_association_is_detected(self):
        frame = pd.DataFrame({"性别": ["男"] * 10 + ["女"] * 10, "偏好": ["A"] * 10 + ["B"] * 10})
        result = chi_square(frame, "性别", "偏好")
        self.assertEqual(result["检验"], "卡方独立性检验")
        self.assertEqual(result["自由度"], 1)
        self.assertTrue(result["显著"])

    def test_one_row_contingency_raises(self):
        frame = pd.DataFrame({"性别": ["男"] * 4, "偏好": ["A", "B", "A", "B"]})
        with self.assertRaises(ValueError):
            chi_square(frame, "性别", "偏好")


@unittest.skipUnless(_STATS_OK, _SKIP_REASON)
class TestAnova(unittest.TestCase):
    def _three_groups(self):
        return pd.DataFrame(
            {
                "组": ["A"] * 5 + ["B"] * 5 + ["C"] * 5,
                "值": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15],
            }
        )

    def test_three_groups(self):
        result = anova(self._three_groups(), "值", "组")
        self.assertEqual(result["检验"], "单因素方差分析")
        self.assertEqual(result["分组"], ["A", "B", "C"])
        self.assertTrue(result["显著"])

    def test_two_groups_raise(self):
        with self.assertRaises(ValueError):
            anova(_frame(), "值", "组")


@unittest.skipUnless(_STATS_OK, _SKIP_REASON)
class TestNormality(unittest.TestCase):
    def test_returns_sample_size_and_conclusion(self):
        values = np.random.default_rng(0).normal(size=100)
        result = normality_test(pd.DataFrame({"值": values}), "值")
        self.assertEqual(result["样本量"], 100)
        self.assertIn("正态性", result["结论"])
        self.assertGreaterEqual(result["p值"], 0.0)
        self.assertLessEqual(result["p值"], 1.0)

    def test_too_few_samples_raise(self):
        with self.assertRaises(ValueError):
            normality_test(pd.DataFrame({"值": [1.0, 2.0]}), "值")


@unittest.skipUnless(_STATS_OK, _SKIP_REASON)
class TestMissingScipy(unittest.TestCase):
    def test_missing_scipy_reports_stats_extra(self):
        with patch.dict(sys.modules, {"scipy": None}):
            with self.assertRaises(ImportError) as ctx:
                t_test(_frame(), "值", "组")
        self.assertIn("wei-data-shu[stats]", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
