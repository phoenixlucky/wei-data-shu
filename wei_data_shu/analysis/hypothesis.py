"""假设检验：t 检验 / 卡方检验 / 单因素方差分析 / 正态性检验（需要 scipy）。

安装::

    pip install wei-data-shu[stats]

所有函数返回字典，包含中文键：``检验``、``统计量``、``p值``、``显著``、``结论``。
"""

from __future__ import annotations

from typing import Any

from ._deps import pd, require_deps

_STATS_EXTRA = "stats"


def _scipy_stats() -> Any:
    try:
        from scipy import stats
    except ImportError as exc:  # pragma: no cover - 取决于环境
        from .._deps import is_installed, missing_message

        raise ImportError(
            missing_message(
                ["scipy"],
                _STATS_EXTRA,
                import_errors={"scipy": f"{type(exc).__name__}: {exc}"},
                installed=is_installed,
            )
        ) from exc
    return stats


def _groups(frame: Any, value: str, group: str) -> tuple[list[str], list[Any]]:
    """按 ``group`` 分组取出 ``value`` 的非空数组。"""
    require_deps("pandas")
    for name in (value, group):
        if name not in frame.columns:
            raise KeyError(f"列不存在: {name}")
    if not pd.api.types.is_numeric_dtype(frame[value]):
        raise ValueError(f"列 {value!r} 不是数值列，无法做均值类检验")

    names: list[str] = []
    samples: list[Any] = []
    for name, part in frame.groupby(group, observed=True)[value]:
        values = part.dropna().to_numpy()
        if len(values) == 0:
            continue
        names.append(str(name))
        samples.append(values)
    if len(samples) < 2:
        raise ValueError("至少需要两个非空分组")
    return names, samples


def _result(method: str, statistic: float, p_value: float, alpha: float, **extra: Any) -> dict[str, Any]:
    significant = bool(p_value < alpha)
    result: dict[str, Any] = {
        "检验": method,
        "统计量": round(float(statistic), 4),
        "p值": round(float(p_value), 6),
        "显著": significant,
        "alpha": alpha,
        "结论": "差异显著" if significant else "差异不显著",
    }
    result.update(extra)
    return result


def t_test(
    dataframe: Any,
    value: str,
    by: str,
    *,
    equal_var: bool = True,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """独立样本 t 检验（比较两组均值）。

    ``equal_var=False`` 使用 Welch t 检验（不假设方差齐性）。
    """
    require_deps("pandas")
    stats = _scipy_stats()
    names, samples = _groups(dataframe, value, by)
    if len(samples) != 2:
        raise ValueError(f"t 检验需要恰好两个分组，当前为 {len(samples)} 个")
    if min(len(sample) for sample in samples) < 2:
        raise ValueError("每组至少需要两个观测值")

    statistic, p_value = stats.ttest_ind(samples[0], samples[1], equal_var=equal_var)
    method = "独立样本 t 检验" if equal_var else "Welch t 检验"
    return _result(method, statistic, p_value, alpha, 分组=names)


def chi_square(
    dataframe: Any,
    row: str,
    column: str,
    *,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """卡方独立性检验（两个分类变量的列联表）。"""
    require_deps("pandas")
    stats = _scipy_stats()
    for name in (row, column):
        if name not in dataframe.columns:
            raise KeyError(f"列不存在: {name}")
    table = pd.crosstab(dataframe[row], dataframe[column])
    if table.shape[0] < 2 or table.shape[1] < 2:
        raise ValueError("卡方检验需要至少 2×2 的列联表")

    statistic, p_value, dof, expected = stats.chi2_contingency(table)
    return _result(
        "卡方独立性检验",
        statistic,
        p_value,
        alpha,
        自由度=int(dof),
        最小期望频数=round(float(expected.min()), 2),
    )


def anova(
    dataframe: Any,
    value: str,
    by: str,
    *,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """单因素方差分析（比较三组及以上均值）。"""
    require_deps("pandas")
    stats = _scipy_stats()
    names, samples = _groups(dataframe, value, by)
    if len(samples) < 3:
        raise ValueError("方差分析建议三组及以上；两组请用 t_test()")
    if min(len(sample) for sample in samples) < 2:
        raise ValueError("每组至少需要两个观测值")

    statistic, p_value = stats.f_oneway(*samples)
    return _result("单因素方差分析", statistic, p_value, alpha, 分组=names)


def normality_test(
    dataframe: Any,
    column: str,
    *,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Shapiro-Wilk 正态性检验（样本量 3–5000）。

    注意结论方向：``显著=True`` 表示拒绝正态性假设（即数据不像正态分布）。
    """
    require_deps("pandas")
    stats = _scipy_stats()
    if column not in dataframe.columns:
        raise KeyError(f"列不存在: {column}")
    values = dataframe[column].dropna().to_numpy()
    if len(values) < 3:
        raise ValueError("正态性检验至少需要 3 个观测值")
    if len(values) > 5000:
        raise ValueError("Shapiro-Wilk 最多支持 5000 个样本，请先抽样")

    statistic, p_value = stats.shapiro(values)
    result = _result("Shapiro-Wilk 正态性检验", statistic, p_value, alpha, 样本量=len(values))
    result["结论"] = "拒绝正态性假设" if result["显著"] else "不能拒绝正态性假设"
    return result


__all__ = ["anova", "chi_square", "normality_test", "t_test"]
