"""Core text and date utilities."""

from __future__ import annotations

import base64
import logging
import time
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

#: 各 ``timeclass`` 在未显式传入 ``Format`` 时使用的默认格式
_DEFAULT_FORMATS = {"date": "%Y%m%d", "time": "%H%M"}


class StringBaba:
    """字符串集合工具。

    ``input_string`` 可以是多行文本，也可以是字符串序列（列表 / 元组 / 任意可迭代对象），
    两种写法都按「一行一项」处理：

    .. code-block:: python

        StringBaba("苹果\\n香蕉").format_string_sql()          # '"苹果","香蕉"'
        StringBaba(["苹果手机", "笔记本"]).filter_string_list(["手机"])  # ['苹果手机']
    """

    def __init__(self, input_string: str | Iterable[str]) -> None:
        self.input_string = input_string

    def _items(self) -> list[str]:
        """把输入统一成去空白、去空项的字符串列表。"""
        if isinstance(self.input_string, str):
            return [line.strip() for line in self.input_string.splitlines() if line.strip()]
        return [str(item).strip() for item in self.input_string if str(item).strip()]

    def format_string_sql(self) -> str:
        """拼成 SQL ``IN`` 子句可用的 ``"a","b"`` 形式。"""
        return '"' + '","'.join(self._items()) + '"'

    def filter_string_list(self, filter_list: Iterable[str]) -> list[str]:
        """筛出包含任一关键字的项（区分大小写，按原始顺序返回）。"""
        keywords = [str(keyword) for keyword in filter_list if str(keyword)]
        return [item for item in self._items() if any(keyword in item for keyword in keywords)]


class DateFormat:
    def __init__(self, interval_day: int, timeclass: str = "date") -> None:
        self.interval_day = interval_day
        self.timeclass = timeclass

    def get_timeparameter(self, Format: str | None = None) -> str | Any:
        """返回按 ``Format`` 格式化的日期/时间。

        ``Format`` 省略时按 ``timeclass`` 取默认值：``date`` 用 ``%Y%m%d``，
        ``time`` 用 ``%H%M``；显式传入的格式一律照用，不再被静默改写。
        """
        default_format = _DEFAULT_FORMATS.get(self.timeclass)
        if self.timeclass == "date":
            return (date.today() - timedelta(days=self.interval_day)).strftime(Format or default_format or "%Y%m%d")
        if self.timeclass == "timestamp":
            return time.localtime(time.time())
        if self.timeclass == "time":
            return time.strftime(Format or default_format or "%H%M", time.localtime(time.time()))
        if self.timeclass == "datetime":
            return datetime.fromtimestamp(int(time.time()))
        raise TypeError("你输入的参数不合理!")

    def datetime_standar(self, df: Any, colname: str, type: str = "") -> Any:
        import pandas as pd

        for index, row in df.iterrows():
            date_value = row[colname]
            if date_value:
                df.at[index, colname] = pd.to_datetime(date_value, format="mixed")
        return df

    def datetime_standar_lost(self, df: Any, colname: str) -> Any:
        import pandas as pd

        if self.timeclass == "date":
            df[colname] = pd.to_datetime(df[colname]).dt.date
        elif self.timeclass == "time":
            formats = ["%Y-%m-%d", "%H:%M:%S", "%Y-%m-%d %H:%M:%S"]
            for fmt in formats:
                try:
                    df[colname] = pd.to_datetime(df[colname], format=fmt)
                    break
                except ValueError:
                    continue
            else:
                logger.warning("Column %s cannot be parsed with the provided formats.", colname)
        else:
            logger.warning("Invalid type. Choose either 'date' or 'time'.")
        return df


def decrypt(bs: str) -> str | None:
    try:
        decoded_bytes = base64.b64decode(bs)
        decoded_str = decoded_bytes.decode("utf-8")
        interval = int(decoded_str[6]) + int(decoded_str[-1]) * 10
        return "".join(decoded_str[index] for index in range(0, len(decoded_str), interval))
    except Exception as exc:
        logger.warning("Error during decryption: %s", exc)
        return None


class eFormat:
    def __init__(self, results: list[list[Any]] | tuple[tuple[Any, ...], ...]) -> None:
        self.results = results

    def toTuple(self) -> bytes | None:
        try:
            results_sql = "(binary('".encode("utf-8")
            for i in range(len(self.results) - 1):
                results_sql = results_sql + (str(self.results[i][0]) + "'),binary('").encode("utf-8")
            return results_sql + (str(self.results[len(self.results) - 1][0]) + "'))").encode("utf-8")
        except Exception as exc:
            logger.warning("eFormat.toTuple 出错: %s", exc)
            return None


__all__ = ["StringBaba", "DateFormat", "decrypt", "eFormat"]
