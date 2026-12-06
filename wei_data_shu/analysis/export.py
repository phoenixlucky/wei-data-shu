"""把 DataFrame 写成 CSV / JSON / Excel（与 :func:`~wei_data_shu.analysis.read_any` 对称）。

Excel 支持一次写多个工作表：``write_excel({"明细": df1, "汇总": df2}, "out.xlsx")``。
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ._deps import pd, require_deps

_CSV_SUFFIXES = {".csv", ".tsv", ".txt"}
_JSON_SUFFIX = ".json"
_EXCEL_SUFFIX = ".xlsx"


def _as_frame(dataframe: Any) -> Any:
    if isinstance(dataframe, pd.DataFrame):
        return dataframe
    return pd.DataFrame(dataframe)


def write_csv(
    dataframe: Any,
    path: str | Path,
    *,
    index: bool = False,
    encoding: str = "utf-8-sig",
    sep: str | None = None,
) -> Path:
    """写出 CSV / TSV；默认带 BOM（``utf-8-sig``），Excel 双击打开不乱码。"""
    require_deps("pandas")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    delimiter = sep if sep is not None else ("\t" if target.suffix.lower() == ".tsv" else ",")
    _as_frame(dataframe).to_csv(target, index=index, encoding=encoding, sep=delimiter)
    return target


def write_json(
    dataframe: Any,
    path: str | Path,
    *,
    orient: str = "records",
    index: bool = False,
    force_ascii: bool = False,
) -> Path:
    """写出 JSON（默认 ``records``：一行一条记录）；中文默认不转义。"""
    require_deps("pandas")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    _as_frame(dataframe).to_json(target, orient=orient, index=index, force_ascii=force_ascii)
    return target


def write_excel(
    dataframe: Any,
    path: str | Path,
    *,
    sheet_name: str = "Sheet1",
    index: bool = False,
) -> Path:
    """写出 ``.xlsx``；``dataframe`` 为 ``{工作表名: DataFrame}`` 时一次写多张表。"""
    require_deps("pandas", "openpyxl")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    sheets: Mapping[str, Any]
    if isinstance(dataframe, Mapping):
        sheets = {(str(name)[:31] or "Sheet1"): frame for name, frame in dataframe.items()}
    else:
        sheets = {sheet_name: dataframe}

    with pd.ExcelWriter(target, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            _as_frame(frame).to_excel(writer, sheet_name=name, index=index)
    return target


def write_any(dataframe: Any, path: str | Path, **kwargs: Any) -> Path:
    """按扩展名把数据写成文件（``.csv`` / ``.tsv`` / ``.txt`` / ``.json`` / ``.xlsx``）。"""
    suffix = Path(path).suffix.lower()
    if suffix in _CSV_SUFFIXES:
        return write_csv(dataframe, path, **kwargs)
    if suffix == _JSON_SUFFIX:
        return write_json(dataframe, path, **kwargs)
    if suffix == _EXCEL_SUFFIX:
        return write_excel(dataframe, path, **kwargs)
    raise ValueError(
        f"不支持的导出格式: {suffix or '(无扩展名)'!r}. 支持: {sorted(_CSV_SUFFIXES | {_JSON_SUFFIX, _EXCEL_SUFFIX})}"
    )


__all__ = ["write_any", "write_csv", "write_excel", "write_json"]
