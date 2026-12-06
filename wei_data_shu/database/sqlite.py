"""SQLite 支持（标准库 ``sqlite3``，零第三方依赖）。

接口与 :class:`~wei_data_shu.database.mysql.MySQLDatabase` 对齐：
``execute_query`` / ``execute_many`` / ``fetch_query`` + ``with`` 上下文管理，
失败统一抛 :class:`SQLiteDatabaseError`。

.. code-block:: python

    from wei_data_shu.database import SQLiteDatabase

    with SQLiteDatabase("shop.db") as db:
        db.execute_query("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT)")
        db.execute_query("INSERT INTO users (name) VALUES (?)", ("张三",))
        rows = db.fetch_query("SELECT * FROM users", dictionary=True)
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Mapping, Sequence

_MEMORY = ":memory:"


class SQLiteDatabaseError(RuntimeError):
    """Raised when a SQLite operation fails."""


class SQLiteDatabase:
    """轻量 SQLite 封装：失败抛异常、支持上下文管理、内存库开箱即用。"""

    def __init__(
        self,
        path: str | Path = _MEMORY,
        *,
        timeout: float = 5.0,
        check_same_thread: bool = True,
        foreign_keys: bool = True,
    ) -> None:
        self.path = str(path)
        if self.path != _MEMORY:
            parent = Path(self.path).expanduser().parent
            if not parent.exists():
                raise FileNotFoundError(f"目录不存在: {parent}")
        try:
            self.connection: sqlite3.Connection | None = sqlite3.connect(
                self.path,
                timeout=timeout,
                check_same_thread=check_same_thread,
            )
            self.connection.execute("PRAGMA foreign_keys = ON" if foreign_keys else "PRAGMA foreign_keys = OFF")
        except sqlite3.Error as err:
            self.connection = None
            raise SQLiteDatabaseError(f"打开 SQLite 数据库失败: {err}") from err

    def __enter__(self) -> "SQLiteDatabase":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def _require_connection(self) -> sqlite3.Connection:
        if self.connection is None:
            raise SQLiteDatabaseError("数据库已关闭，请先调用 connect()")
        return self.connection

    def close(self) -> None:
        """关闭连接；可重复调用。"""
        if self.connection is not None:
            try:
                self.connection.close()
            except sqlite3.Error as err:  # pragma: no cover - defensive
                raise SQLiteDatabaseError(f"关闭 SQLite 连接失败: {err}") from err
            finally:
                self.connection = None

    def connect(self) -> None:
        """重新打开连接（关闭后可用）。"""
        if self.connection is not None:
            return
        self.connection = sqlite3.connect(
            self.path,
            timeout=5.0,
            check_same_thread=True,
        )

    # ------------------------------------------------------------------ 写入
    def execute_query(self, query: str, params: Any = None) -> None:
        """执行单条语句并提交；``params`` 传 ``list`` 时按 ``executemany`` 批量执行。

        批量参数请传 ``[(...), (...)]``；单条语句传 ``tuple`` / ``dict``。
        """
        connection = self._require_connection()
        try:
            if params is None:
                connection.execute(query)
            elif isinstance(params, list):
                connection.executemany(query, params)
            else:
                connection.execute(query, params)
            connection.commit()
        except sqlite3.Error as err:
            connection.rollback()
            raise SQLiteDatabaseError(f"执行 SQL 失败: {err}") from err

    def execute_many(self, query: str, params_list: Sequence[Sequence[Any] | Mapping[str, Any]]) -> None:
        """批量执行并提交。"""
        connection = self._require_connection()
        try:
            connection.executemany(query, params_list)
            connection.commit()
        except sqlite3.Error as err:
            connection.rollback()
            raise SQLiteDatabaseError(f"批量执行失败: {err}") from err

    def execute_script(self, script: str) -> None:
        """执行多语句脚本（建表 / 初始化数据）；已提交。"""
        connection = self._require_connection()
        try:
            connection.executescript(script)
            connection.commit()
        except sqlite3.Error as err:
            connection.rollback()
            raise SQLiteDatabaseError(f"执行脚本失败: {err}") from err

    # ------------------------------------------------------------------ 查询
    def fetch_query(self, query: str, params: Any = None, dictionary: bool = False) -> list[Any]:
        """执行查询并返回全部行：默认元组列表，``dictionary=True`` 返回 dict 列表。"""
        connection = self._require_connection()
        cursor = connection.cursor()
        if dictionary:
            cursor.row_factory = sqlite3.Row
        try:
            if params is None:
                cursor.execute(query)
            else:
                cursor.execute(query, params)
            rows = cursor.fetchall()
        except sqlite3.Error as err:
            raise SQLiteDatabaseError(f"查询失败: {err}") from err
        finally:
            cursor.close()
        return [dict(row) for row in rows] if dictionary else [tuple(row) for row in rows]

    def tables(self) -> list[str]:
        """返回当前库中的用户表名（按名称排序，不含 ``sqlite_*`` 内部表）。"""
        rows = self.fetch_query("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
        return [row[0] for row in rows if not str(row[0]).startswith("sqlite_")]


__all__ = ["SQLiteDatabase", "SQLiteDatabaseError"]
