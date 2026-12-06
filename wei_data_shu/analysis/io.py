"""Universal data loading helpers (files/URLs -> DataFrame)."""

from __future__ import annotations

from collections.abc import Mapping
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any

from ._deps import pd, require_deps

_CSV_ALIASES = {".csv", ".tsv", ".txt"}
_EXCEL_ALIASES = {".xlsx", ".xls", ".xlsm"}

#: 未显式指定编码时依次尝试的候选：``utf-8-sig`` 剥离 BOM，``gbk`` 兜底 Excel 导出的中文 CSV
_FALLBACK_ENCODINGS = ("utf-8-sig", "gbk")

_URL_FORMATS = {"json", "csv", "tsv", "xlsx", "xlsm"}

#: Content-Type 关键字 -> 数据格式（按顺序匹配，先命中先用）
_CONTENT_TYPE_FORMATS = (
    ("json", "json"),
    ("tab-separated", "tsv"),
    ("csv", "csv"),
    ("spreadsheetml", "xlsx"),
    ("excel", "xlsx"),
)

_USER_AGENT = "wei-data-shu (https://github.com/phoenixlucky/wei-data-shu)"


def _read_text_data(reader: Any, path: str | Path, encoding: str | None, kwargs: dict[str, Any]) -> Any:
    """用候选编码读取文本数据；显式传入 ``encoding`` 时只用该编码。"""
    if encoding is not None:
        return reader(path, encoding=encoding, **kwargs)
    error: UnicodeDecodeError | None = None
    for candidate in _FALLBACK_ENCODINGS:
        try:
            return reader(path, encoding=candidate, **kwargs)
        except UnicodeDecodeError as exc:
            error = exc
    if error is not None:
        raise error
    raise ValueError(f"无法读取文本数据: {path}")


def read_csv(path: str | Path, encoding: str | None = None, **kwargs: Any) -> Any:
    """Read a CSV/TSV file into a DataFrame.

    UTF-8 的 BOM 会被自动剥离；未指定 ``encoding`` 时在解码失败后退回 ``gbk``，
    以兼容 Excel 导出的中文 CSV。其余关键字参数转发给 :func:`pandas.read_csv`。
    """
    require_deps("pandas")
    return _read_text_data(pd.read_csv, path, encoding, kwargs)


def read_json(path: str | Path, encoding: str | None = None, **kwargs: Any) -> Any:
    """Read a JSON file into a DataFrame.

    编码处理同 :func:`read_csv`；其余参数转发给 :func:`pandas.read_json`。
    """
    require_deps("pandas")
    return _read_text_data(pd.read_json, path, encoding, kwargs)


def read_excel(
    path: str | Path,
    sheet_name: str | int | list[str] | list[int] | None = 0,
    **kwargs: Any,
) -> Any:
    """Read an Excel workbook sheet into a DataFrame.

    Extra keyword arguments are forwarded to :func:`pandas.read_excel`.
    """
    require_deps("pandas")
    try:
        import openpyxl  # noqa: F401
    except ImportError:  # pragma: no cover
        raise ImportError(
            "读取 Excel 需要 openpyxl, 请安装可选依赖: pip install wei-data-shu[analysis] (或 wei-data-shu[excel])"
        ) from None
    return pd.read_excel(path, sheet_name=sheet_name, **kwargs)


def read_any(path: str | Path, **kwargs: Any) -> Any:
    """Read a data file into a DataFrame by dispatching on its extension.

    Supported: CSV/TSV/TXT, JSON, Excel (xlsx/xls/xlsm).
    """
    suffix = Path(path).suffix.lower()
    if suffix in _CSV_ALIASES:
        sep = kwargs.pop("sep", "\t" if suffix == ".tsv" else ",")
        return read_csv(path, sep=sep, **kwargs)
    if suffix == ".json":
        return read_json(path, **kwargs)
    if suffix in _EXCEL_ALIASES:
        return read_excel(path, **kwargs)
    raise ValueError(f"不支持的文件类型: {suffix!r}. 支持的扩展名: {sorted(_CSV_ALIASES | _EXCEL_ALIASES | {'.json'})}")


def _guess_url_format(url: str, content_type: str) -> str:
    """按 URL 后缀、其次 Content-Type 推断格式；都判断不出时抛 ``ValueError``。"""
    suffix = Path(url.split("?", 1)[0].split("#", 1)[0]).suffix.lower()
    if suffix == ".json":
        return "json"
    if suffix in {".tsv"}:
        return "tsv"
    if suffix in {".csv", ".txt"}:
        return "csv"
    if suffix in {".xlsx", ".xlsm"}:
        return "xlsx"

    lowered = (content_type or "").lower()
    for marker, data_format in _CONTENT_TYPE_FORMATS:
        if marker in lowered:
            return data_format
    raise ValueError(
        f"无法判断 {url} 的数据格式（Content-Type: {content_type or '未知'}），请显式传 format="
        + " / ".join(sorted(_URL_FORMATS))
    )


def _decode_content(content: bytes, encoding: str | None) -> str:
    """按候选编码解码响应体；显式传入的编码只用它。"""
    candidates = [encoding] if encoding else list(_FALLBACK_ENCODINGS)
    for candidate in candidates:
        try:
            return content.decode(candidate)
        except UnicodeDecodeError:
            continue
    return content.decode(encoding or "utf-8", errors="replace")


def read_url(
    url: str,
    *,
    format: str | None = None,
    params: Mapping[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
    timeout: float = 10.0,
    encoding: str | None = None,
    **kwargs: Any,
) -> Any:
    """把 HTTP(S) 上的数据拉取并解析成 DataFrame。

    格式按 ``format`` > URL 后缀 > ``Content-Type`` 推断，支持 ``json`` / ``csv`` / ``tsv`` / ``xlsx``。
    其余关键字参数转发给对应的 ``pandas.read_*``。

    Examples:
        >>> read_url("https://api.example.com/sales", params={"month": "2026-12"})
        >>> read_url("https://example.com/export", format="csv", encoding="gbk")
    """
    require_deps("pandas")
    import requests

    if format is not None and format.lower() not in _URL_FORMATS:
        raise ValueError(f"不支持的数据格式: {format!r}, 可选: {sorted(_URL_FORMATS)}")

    request_headers = {"User-Agent": _USER_AGENT}
    if headers:
        request_headers.update(headers)

    try:
        response = requests.get(url, params=params, headers=request_headers, timeout=timeout)
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        raise ValueError(f"下载失败: {url}: {exc}") from exc

    resolved = (format or _guess_url_format(url, response.headers.get("Content-Type", ""))).lower()
    if resolved == "json":
        return pd.read_json(BytesIO(response.content), **kwargs)
    if resolved in {"csv", "tsv"}:
        text = _decode_content(response.content, encoding)
        sep = kwargs.pop("sep", "\t" if resolved == "tsv" else ",")
        return pd.read_csv(StringIO(text), sep=sep, **kwargs)
    require_deps("openpyxl")
    return pd.read_excel(BytesIO(response.content), **kwargs)


__all__ = ["read_csv", "read_json", "read_excel", "read_any", "read_url"]
