"""Tests for the analysis statistics helpers (describe / correlation / pivot / sample)."""

from __future__ import annotations

import unittest

try:
    import pandas as pd

    from wei_data_shu.analysis import correlation, describe, pivot, sample

    _ANALYSIS_OK = True
except ImportError:  # pragma: no cover - 依赖缺失时整体跳过
    _ANALYSIS_OK = False

_SKIP_REASON = "analysis extras 未安装或不可用（pip install wei-data-shu[analysis]）"


def _frame():
    return pd.DataFrame(
        {
            "日期": ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"],
            "渠道": ["电商", "门店", "电商", "门店"],
            "销售额": [100.0, 200.0, 300.0, 400.0],
            "订单": [1, 2, 3, 4],
        }
    )


@unittest.skipUnless(_ANALYSIS_OK, _SKIP_REASON)
class TestDescribe(unittest.TestCase):
    def test_returns_chinese_columns_and_missing_ratio(self):
        frame = _frame()
        frame.loc[0, "销售额"] = None
        summary = describe(frame)
        self.assertEqual(list(summary.columns)[0], "数量")
        self.assertEqual(list(summary.columns)[-1], "缺失率")
        self.assertEqual(summary.loc["销售额", "缺失率"], 0.25)
        self.assertEqual(summary.loc["订单", "数量"], 4.0)
        self.assertIn("偏度", summary.columns)
        self.assertIn("峰度", summary.columns)

    def test_numeric_columns_are_excluded(self):
        summary = describe(_frame())
        self.assertNotIn("渠道", summary.index)
        self.assertEqual(set(summary.index), {"销售额", "订单"})

    def test_column_subset_is_respected(self):
        summary = describe(_frame(), columns=["销售额"])
        self.assertEqual(list(summary.index), ["销售额"])

    def test_unknown_column_raises(self):
        with self.assertRaises(KeyError):
            describe(_frame(), columns=["不存在"])

    def test_no_numeric_columns_raises(self):
        with self.assertRaises(ValueError):
            describe(pd.DataFrame({"名称": ["a", "b"]}))


@unittest.skipUnless(_ANALYSIS_OK, _SKIP_REASON)
class TestCorrelation(unittest.TestCase):
    def test_perfect_positive_correlation(self):
        corr = correlation(_frame())
        self.assertAlmostEqual(corr.loc["销售额", "订单"], 1.0, places=4)
        self.assertEqual(corr.shape, (2, 2))

    def test_unknown_method_raises(self):
        with self.assertRaises(ValueError):
            correlation(_frame(), method="bogus")

    def test_requires_two_numeric_columns(self):
        with self.assertRaises(ValueError):
            correlation(_frame()[["销售额"]])


@unittest.skipUnless(_ANALYSIS_OK, _SKIP_REASON)
class TestPivot(unittest.TestCase):
    def test_pivot_aggregates_by_group(self):
        table = pivot(_frame(), index="渠道", values="销售额", aggfunc="sum")
        self.assertEqual(table.loc["电商", "销售额"], 400.0)
        self.assertEqual(table.loc["门店", "销售额"], 600.0)


@unittest.skipUnless(_ANALYSIS_OK, _SKIP_REASON)
class TestSample(unittest.TestCase):
    def test_sample_by_count(self):
        self.assertEqual(len(sample(_frame(), n=2, random_state=0)), 2)

    def test_sample_by_fraction(self):
        self.assertEqual(len(sample(_frame(), frac=0.5, random_state=0)), 2)

    def test_requires_exactly_one_of_n_or_frac(self):
        with self.assertRaises(ValueError):
            sample(_frame())
        with self.assertRaises(ValueError):
            sample(_frame(), n=1, frac=0.5)

    def test_stratified_sample_keeps_groups(self):
        result = sample(_frame(), n=2, stratify="渠道", random_state=0)
        self.assertEqual(len(result), 2)
        self.assertEqual(set(result["渠道"]), {"电商", "门店"})

    def test_stratify_accepts_label_sequence(self):
        result = sample(_frame(), n=2, stratify=["a", "a", "b", "b"], random_state=0)
        self.assertEqual(len(result), 2)

    def test_stratify_label_length_mismatch_raises(self):
        with self.assertRaises(ValueError):
            sample(_frame(), n=2, stratify=["a"])

    def test_stratify_missing_column_raises(self):
        with self.assertRaises(KeyError):
            sample(_frame(), n=1, stratify="不存在")


if __name__ == "__main__":
    unittest.main()
