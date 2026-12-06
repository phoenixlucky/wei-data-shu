"""PostgreSQL 支持（可选依赖 ``psycopg`` 3）。

安装::

    pip install wei-data-shu[postgres]

接口与 :class:`~wei_data_shu.database.mysql.MySQLDatabase` 对齐：
``execute_query`` / ``execute_many`` / ``fetch_query`` + ``with`` 上下文管理，
失败统一抛 :class:`PostgresDatabaseError`。缺少 ``psycopg`` 时构造即抛带安装提示的
``ImportError``，不会影响 ``import wei_data_shu.database``。
"""

from __future__ import annotations

import logging
from typing import Any, Mapping, Sequence

logger = logging.getLogger(__name__)

try:  # pragma: no cover - 取决于是否安装 [postgres]
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]


class PostgresDatabaseError(RuntimeError):
    """Raised when a PostgreSQL operation fails."""


class PostgresDatabase:
    """轻量 PostgreSQL 封装：失败抛异常、支持上下文管理、可选字典行。"""

    def __init__(self, config: Mapping[str, Any]) -> None:
        self.config = dict(config)
        self.connection: Any = None
        self.connect()

    def __enter__(self) -> "PostgresDatabase":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def connect(self) -> None:
        """建立连接；缺少 psycopg 时给出安装提示。"""
        if psycopg is None:
            raise ImportError("连接 PostgreSQL 需要 psycopg，请安装: pip install wei-data-shu[postgres]")
        try:
            self.connection = psycopg.connect(**self.config)
        except Exception as err:  # psycopg 的连接异常类型随版本变化
            self.connection = None
            raise PostgresDatabaseError(f"连接 PostgreSQL 失败: {err}") from err
        logger.info("Connected to PostgreSQL database")

    def close(self) -> None:
        """关闭连接；可重复调用。"""
        if self.connection is not None:
            try:
                self.connection.close()
            except Exception as err:  # pragma: no cover - defensive
                raise PostgresDatabaseError(f"关闭 PostgreSQL 连接失败: {err}") from err
            finally:
                self.connection = None
                logger.info("PostgreSQL connection closed")

    def _require_connection(self) -> Any:
        if self.connection is None:
            raise PostgresDatabaseError("数据库未连接，请先调用 connect()")
        return self.connection

    # ------------------------------------------------------------------ 写入
    def execute_query(self, query: str, params: Any = None) -> None:
        """执行单条语句并提交；``params`` 传 ``list`` 时按 ``executemany`` 批量执行。"""
        connection = self._require_connection()
        cursor = None
        try:
            cursor = connection.cursor()
            if params is None:
                cursor.execute(query)
            elif isinstance(params, list):
                cursor.executemany(query, params)
            else:
                cursor.execute(query, params)
            connection.commit()
        except Exception as err:
            connection.rollback()
            raise PostgresDatabaseError(f"执行 SQL 失败: {err}") from err
        finally:
            if cursor is not None:
                cursor.close()

    def execute_many(self, query: str, params_list: Sequence[Sequence[Any] | Mapping[str, Any]]) -> None:
        """批量执行并提交。"""
        connection = self._require_connection()
        cursor = None
        try:
            cursor = connection.cursor()
            cursor.executemany(query, params_list)
            connection.commit()
        except Exception as err:
            connection.rollback()
            raise PostgresDatabaseError(f"批量执行失败: {err}") from err
        finally:
            if cursor is not None:
                cursor.close()

    # ------------------------------------------------------------------ 查询
    def fetch_query(self, query: str, params: Any = None, dictionary: bool = False) -> list[Any]:
        """执行查询并返回全部行：默认元组列表，``dictionary=True`` 返回 dict 列表。"""
        connection = self._require_connection()
        cursor = None
        try:
            cursor = (
                connection.cursor(row_factory=dict_row) if dictionary and dict_row is not None else connection.cursor()
            )
            if params is None:
                cursor.execute(query)
            else:
                cursor.execute(query, params)
            rows = cursor.fetchall()
        except Exception as err:
            raise PostgresDatabaseError(f"查询失败: {err}") from err
        finally:
            if cursor is not None:
                cursor.close()
        return [dict(row) for row in rows] if dictionary else [tuple(row) for row in rows]

    def tables(self, schema: str = "public") -> list[str]:
        """返回指定 schema 下的用户表名（按名称排序）。"""
        rows = self.fetch_query(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = %s AND table_type = 'BASE TABLE' ORDER BY table_name",
            (schema,),
        )
        return [row[0] for row in rows]


__all__ = ["PostgresDatabase", "PostgresDatabaseError"]
