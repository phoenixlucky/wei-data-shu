"""描述统计、相关分析、透视表与抽样（只依赖 pandas）。

这些函数都是薄封装：输入 DataFrame（或可转成 DataFrame 的二维数据），返回新的
DataFrame / 结果表，不改动入参。假设检验（t 检验 / 卡方 / ANOVA）需要 scipy，
不在本模块范围内。
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ._deps import pd, require_deps

_STAT_RENAME = {
    "count": "数量",
    "mean": "均值",
    "std": "标准差",
    "min": "最小值",
    "25%": "25%分位",
    "50%": "中位数",
    "75%": "75%分位",
    "max": "最大值",
}
_STAT_ORDER = [
    "数量",
    "均值",
    "标准差",
    "最小值",
    "25%分位",
    "中位数",
    "75%分位",
    "最大值",
    "偏度",
    "峰度",
    "缺失率",
]
_CORR_METHODS = ("pearson", "spearman", "kendall")


def _as_frame(dataframe: Any) -> Any:
    if isinstance(dataframe, pd.DataFrame):
        return dataframe
    return pd.DataFrame(dataframe)


def _select(frame: Any, columns: Iterable[str] | None) -> Any:
    if columns is None:
        return frame
    names = [str(name) for name in columns]
    missing = [name for name in names if name not in frame.columns]
    if missing:
        raise KeyError(f"列不存在: {missing}")
    return frame[names]


def describe(dataframe: Any, columns: Iterable[str] | None = None) -> Any:
    """返回数值列的描述统计（数量/均值/标准差/分位/偏度/峰度/缺失率）。

    ``columns`` 省略时取全部列中的数值列；没有数值列时抛 ``ValueError``。
    """
    require_deps("pandas")
    frame = _select(_as_frame(dataframe), columns)
    numeric = frame.select_dtypes(include=["number"])
    if numeric.shape[1] == 0:
        raise ValueError("没有可统计的数值列")

    summary = numeric.describe().T.rename(columns=_STAT_RENAME)
    summary["偏度"] = numeric.skew()
    summary["峰度"] = numeric.kurt()
    summary["缺失率"] = numeric.isna().mean()
    summary.index.name = "列名"
    return summary[_STAT_ORDER]


def correlation(
    dataframe: Any,
    columns: Iterable[str] | None = None,
    method: str = "pearson",
    round_to: int | None = 4,
) -> Any:
    """返回数值列的相关矩阵（``pearson`` / ``spearman`` / ``kendall``）。"""
    require_deps("pandas")
    if method not in _CORR_METHODS:
        raise ValueError(f"不支持的相关方法: {method!r}, 可选: {_CORR_METHODS}")
    numeric = _select(_as_frame(dataframe), columns).select_dtypes(include=["number"])
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值列才能计算相关性")
    result = numeric.corr(method=method)
    return result.round(round_to) if round_to is not None else result


def pivot(
    dataframe: Any,
    index: str | list[str],
    columns: str | list[str] | None = None,
    values: str | list[str] | None = None,
    aggfunc: str = "mean",
    fill_value: Any = None,
    margins: bool = False,
) -> Any:
    """透视表封装（``pandas.pivot_table``），默认按均值聚合。"""
    require_deps("pandas")
    return pd.pivot_table(
        _as_frame(dataframe),
        index=index,
        columns=columns,
        values=values,
        aggfunc=aggfunc,
        fill_value=fill_value,
        margins=margins,
    )


def sample(
    dataframe: Any,
    n: int | None = None,
    frac: float | None = None,
    stratify: str | Iterable[Any] | None = None,
    random_state: int | None = None,
    replace: bool = False,
) -> Any:
    """随机抽样，支持按比例（``frac``）或条数（``n``），以及分层抽样。

    ``stratify`` 可传列名或与行数等长的分层标签；分层时按各组占比分配条数
    （最大余额法），保证总数尽量等于 ``n``。
    """
    require_deps("pandas")
    frame = _as_frame(dataframe)
    if (n is None) == (frac is None):
        raise ValueError("n 与 frac 必须且只能提供一个")

    if stratify is None:
        return frame.sample(n=n, frac=frac, replace=replace, random_state=random_state)

    key = stratify if isinstance(stratify, str) else "__stratum__"
    if not isinstance(stratify, str):
        labels = list(stratify)
        if len(labels) != len(frame):
            raise ValueError("stratify 标签数量必须与数据行数一致")
        frame = frame.assign(**{key: labels})
    if key not in frame.columns:
        raise KeyError(f"分层列不存在: {key}")

    groups = frame.groupby(key, observed=True, group_keys=False)
    if frac is not None:
        return groups.sample(frac=frac, replace=replace, random_state=random_state)

    if n is None:  # 前面的校验已保证 n 与 frac 二选一，这里只用于收窄类型
        raise ValueError("n 与 frac 必须且只能提供一个")

    counts = frame[key].value_counts()
    raw = counts / counts.sum() * int(n)
    allocation = {name: int(value) for name, value in raw.items()}
    remainder = int(n) - sum(allocation.values())
    if remainder > 0:
        fractions = (raw - raw.astype(int)).sort_values(ascending=False)
        for name in fractions.index[:remainder]:
            allocation[name] = allocation.get(name, 0) + 1

    parts = []
    for name, group in groups:
        take = min(allocation.get(name, 0), len(group))
        if take:
            parts.append(group.sample(n=take, replace=replace, random_state=random_state))
    result = pd.concat(parts) if parts else frame.iloc[0:0]
    return result.sample(frac=1, random_state=random_state) if len(result) > 1 else result


__all__ = ["correlation", "describe", "pivot", "sample"]
