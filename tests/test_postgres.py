"""Tests for the PostgreSQL backend (0.17.0), using a fake psycopg driver."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from wei_data_shu.database import PostgresDatabase, PostgresDatabaseError
from wei_data_shu.database import postgres as postgres_module

_DICT_ROW = object()


class _FakeCursor:
    def __init__(self, rows=None, row_factory=None):
        self.rows = rows if rows is not None else []
        self.row_factory = row_factory
        self.executed: list[tuple] = []
        self.closed = False

    def execute(self, query, params=None):
        self.executed.append((query, params))
        if "information_schema" in query:
            self.rows = [("users",), ("orders",)]

    def executemany(self, query, params_list):
        self.executed.append((query, list(params_list)))

    def fetchall(self):
        if self.row_factory is _DICT_ROW:
            return [dict(zip(["id", "name"], row)) for row in self.rows]
        return [tuple(row) for row in self.rows]

    def close(self):
        self.closed = True


class _FakeConnection:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.committed = 0
        self.rolled_back = 0
        self.closed = False
        self.cursors: list[_FakeCursor] = []

    def cursor(self, row_factory=None):
        cursor = _FakeCursor(self.rows, row_factory)
        self.cursors.append(cursor)
        return cursor

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1

    def close(self):
        self.closed = True


def _fake_psycopg(connection):
    return SimpleNamespace(connect=lambda **kwargs: connection)


class TestMissingDependency(unittest.TestCase):
    def test_missing_psycopg_reports_postgres_extra(self):
        if postgres_module.psycopg is not None:
            self.skipTest("当前环境已安装 psycopg")
        with self.assertRaises(ImportError) as ctx:
            PostgresDatabase({"host": "db", "dbname": "shop"})
        self.assertIn("wei-data-shu[postgres]", str(ctx.exception))


class TestPostgresWithFakeDriver(unittest.TestCase):
    def setUp(self):
        self.connection = _FakeConnection(rows=[(1, "a"), (2, "b")])
        self.psycopg_patch = patch.object(postgres_module, "psycopg", _fake_psycopg(self.connection))
        self.dict_row_patch = patch.object(postgres_module, "dict_row", _DICT_ROW)
        self.psycopg_patch.start()
        self.dict_row_patch.start()
        self.addCleanup(self.psycopg_patch.stop)
        self.addCleanup(self.dict_row_patch.stop)

    def test_execute_query_commits_and_closes_cursor(self):
        with PostgresDatabase({"host": "db"}) as db:
            db.execute_query("INSERT INTO t VALUES (%s)", (1,))
        cursor = self.connection.cursors[-1]
        self.assertEqual(cursor.executed, [("INSERT INTO t VALUES (%s)", (1,))])
        self.assertEqual(self.connection.committed, 1)
        self.assertTrue(cursor.closed)

    def test_list_params_run_executemany(self):
        with PostgresDatabase({"host": "db"}) as db:
            db.execute_query("INSERT INTO t VALUES (%s)", [(1,), (2,)])
        self.assertEqual(self.connection.cursors[-1].executed[0][1], [(1,), (2,)])

    def test_fetch_query_returns_tuples(self):
        with PostgresDatabase({"host": "db"}) as db:
            self.assertEqual(db.fetch_query("SELECT * FROM t"), [(1, "a"), (2, "b")])

    def test_fetch_query_dictionary(self):
        with PostgresDatabase({"host": "db"}) as db:
            self.assertEqual(
                db.fetch_query("SELECT * FROM t", dictionary=True), [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}]
            )

    def test_execute_many(self):
        with PostgresDatabase({"host": "db"}) as db:
            db.execute_many("INSERT INTO t VALUES (%s)", [(1,), (2,)])
        self.assertEqual(self.connection.committed, 1)

    def test_tables_lists_public_schema(self):
        with PostgresDatabase({"host": "db"}) as db:
            self.assertEqual(db.tables(), ["users", "orders"])

    def test_context_manager_closes_connection(self):
        with PostgresDatabase({"host": "db"}) as db:
            self.assertIsNotNone(db.connection)
        self.assertIsNone(db.connection)
        self.assertTrue(self.connection.closed)

    def test_connect_failure_is_wrapped(self):
        with patch.object(postgres_module, "psycopg", SimpleNamespace(connect=self._boom)):
            with self.assertRaises(PostgresDatabaseError):
                PostgresDatabase({"host": "db"})

    @staticmethod
    def _boom(**kwargs):
        raise RuntimeError("connection refused")

    def test_query_failure_is_wrapped(self):
        with PostgresDatabase({"host": "db"}) as db:
            with patch.object(self.connection, "cursor", side_effect=RuntimeError("boom")):
                with self.assertRaises(PostgresDatabaseError):
                    db.fetch_query("SELECT 1")

    def test_write_failure_rolls_back(self):
        with PostgresDatabase({"host": "db"}) as db:
            with patch.object(_FakeCursor, "execute", side_effect=RuntimeError("boom")):
                with self.assertRaises(PostgresDatabaseError):
                    db.execute_query("INSERT INTO t VALUES (1)")
        self.assertEqual(self.connection.rolled_back, 1)


if __name__ == "__main__":
    unittest.main()
