"""Tests for the SQLite backend (0.14.0)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from wei_data_shu.database import SQLiteDatabase, SQLiteDatabaseError


class TestSQLiteCrud(unittest.TestCase):
    def setUp(self):
        self.db = SQLiteDatabase(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute_query("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")

    def test_insert_and_fetch_tuples(self):
        self.db.execute_query("INSERT INTO users (name) VALUES (?)", ("张三",))
        self.assertEqual(self.db.fetch_query("SELECT name FROM users"), [("张三",)])

    def test_fetch_dictionary(self):
        self.db.execute_query("INSERT INTO users (name) VALUES (?)", ("张三",))
        self.assertEqual(self.db.fetch_query("SELECT name FROM users", dictionary=True), [{"name": "张三"}])

    def test_list_params_run_executemany(self):
        self.db.execute_query("INSERT INTO users (name) VALUES (?)", [("张三",), ("李四",)])
        self.assertEqual(len(self.db.fetch_query("SELECT * FROM users")), 2)

    def test_execute_many(self):
        self.db.execute_many("INSERT INTO users (name) VALUES (?)", [("a",), ("b",), ("c",)])
        self.assertEqual(self.db.fetch_query("SELECT COUNT(*) FROM users"), [(3,)])

    def test_execute_script(self):
        self.db.execute_script("CREATE TABLE t (x INTEGER); INSERT INTO t VALUES (1); INSERT INTO t VALUES (2);")
        self.assertIn("t", self.db.tables())
        self.assertEqual(self.db.fetch_query("SELECT SUM(x) FROM t"), [(3,)])

    def test_dictionary_params(self):
        self.db.execute_query("INSERT INTO users (name) VALUES (:name)", {"name": "王五"})
        self.assertEqual(self.db.fetch_query("SELECT name FROM users"), [("王五",)])

    def test_empty_result_is_empty_list(self):
        self.assertEqual(self.db.fetch_query("SELECT * FROM users"), [])


class TestSQLiteErrors(unittest.TestCase):
    def test_bad_sql_raises(self):
        with SQLiteDatabase(":memory:") as db:
            with self.assertRaises(SQLiteDatabaseError):
                db.fetch_query("SELECT * FROM missing_table")

    def test_write_failure_raises(self):
        with SQLiteDatabase(":memory:") as db:
            with self.assertRaises(SQLiteDatabaseError):
                db.execute_query("INSERT INTO missing_table VALUES (1)")

    def test_missing_parent_directory_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                SQLiteDatabase(Path(tmp) / "nope" / "shop.db")

    def test_closed_database_raises(self):
        db = SQLiteDatabase(":memory:")
        db.close()
        with self.assertRaises(SQLiteDatabaseError):
            db.fetch_query("SELECT 1")


class TestSQLiteLifecycle(unittest.TestCase):
    def test_file_database_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shop.db"
            with SQLiteDatabase(path) as db:
                db.execute_query("CREATE TABLE t (x INTEGER)")
                db.execute_query("INSERT INTO t VALUES (1)")
            self.assertTrue(path.is_file())
            with SQLiteDatabase(path) as db:
                self.assertEqual(db.fetch_query("SELECT x FROM t"), [(1,)])

    def test_context_manager_closes_connection(self):
        with SQLiteDatabase(":memory:") as db:
            self.assertIsNotNone(db.connection)
        self.assertIsNone(db.connection)

    def test_tables_excludes_internal_tables(self):
        with SQLiteDatabase(":memory:") as db:
            db.execute_query("CREATE TABLE a (x INTEGER)")
            db.execute_query("CREATE TABLE b (x INTEGER)")
            self.assertEqual(db.tables(), ["a", "b"])

    def test_close_is_idempotent(self):
        db = SQLiteDatabase(":memory:")
        db.close()
        db.close()

    def test_reconnect_after_close(self):
        db = SQLiteDatabase(":memory:")
        db.close()
        db.connect()
        self.assertIsNotNone(db.connection)
        db.close()


if __name__ == "__main__":
    unittest.main()
