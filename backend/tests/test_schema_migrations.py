"""Schema: db.sql và chuỗi migration phải khớp nhau (không có PostgreSQL trong CI nên kiểm tra tĩnh),
và schema_features hoạt động đúng trên SQLite."""

import logging
import re
import time
from pathlib import Path

import pytest
from sqlalchemy import text

import schema_features
from extensions import db

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = sorted((ROOT / "backend" / "migrations").glob("*.sql"))
DB_SQL = (ROOT / "db.sql").read_text(encoding="utf-8")


def _strip_comments(sql):
    return re.sub(r"--[^\n]*", "", sql)


def _table_body(sql, table):
    match = re.search(rf"CREATE TABLE(?: IF NOT EXISTS)? {table}\s*\((.*?)\n\);", _strip_comments(sql), re.S | re.I)
    return match.group(1) if match else None


def test_migration_numbers_are_contiguous():
    numbers = [int(p.name.split("_", 1)[0]) for p in MIGRATIONS]
    assert numbers == list(range(1, len(numbers) + 1)), f"thiếu hoặc trùng số migration: {numbers}"


@pytest.mark.parametrize("path", MIGRATIONS, ids=lambda p: p.name)
def test_migration_is_idempotent(path):
    sql = _strip_comments(path.read_text(encoding="utf-8"))
    assert not re.search(r"CREATE TABLE (?!IF NOT EXISTS)", sql, re.I), "CREATE TABLE thiếu IF NOT EXISTS"
    assert not re.search(r"ADD COLUMN (?!IF NOT EXISTS)", sql, re.I), "ADD COLUMN thiếu IF NOT EXISTS"
    assert not re.search(r"CREATE (UNIQUE )?INDEX (?!IF NOT EXISTS)", sql, re.I), "CREATE INDEX thiếu IF NOT EXISTS"


@pytest.mark.parametrize("path", MIGRATIONS, ids=lambda p: p.name)
def test_everything_a_migration_adds_is_in_db_sql(path):
    sql = _strip_comments(path.read_text(encoding="utf-8"))
    for table in re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", sql, re.I):
        assert _table_body(DB_SQL, table) is not None, f"db.sql thiếu bảng {table} (migration {path.name})"
    for alter in re.finditer(r"ALTER TABLE (\w+)(.*?);", sql, re.S | re.I):
        table = alter.group(1)
        body = _table_body(DB_SQL, table)
        assert body is not None, f"db.sql thiếu bảng {table}"
        for column in re.findall(r"ADD COLUMN IF NOT EXISTS (\w+)", alter.group(2), re.I):
            assert re.search(rf"\b{column}\b", body), f"db.sql thiếu cột {table}.{column} (migration {path.name})"
    for index in re.findall(r"CREATE (?:UNIQUE )?INDEX IF NOT EXISTS (\w+)", sql, re.I):
        assert re.search(rf"INDEX (?:IF NOT EXISTS )?{index}\b", DB_SQL, re.I), f"db.sql thiếu index {index}"


def test_optional_schema_map_matches_migrations_and_db_sql():
    names = {p.stem for p in MIGRATIONS}
    for (table, column), migration in schema_features.OPTIONAL_SCHEMA.items():
        assert migration in names, f"{migration} không có trong migrations/"
        body = _table_body(DB_SQL, table)
        assert body is not None, f"db.sql thiếu bảng {table}"
        if column:
            assert re.search(rf"\b{column}\b", body), f"db.sql thiếu cột {table}.{column}"


# ---------------------------------------------------------------- schema_features (SQLite)

@pytest.fixture()
def features(app):
    schema_features.clear_cache()
    with app.app_context():
        yield schema_features
    schema_features.clear_cache()


def test_has_table_and_column_on_sqlite(features):
    assert features.has_table("students") is True
    assert features.has_column("students", "email") is True
    assert features.has_column("students", "nope") is False
    assert features.has_table("nope") is False
    assert features.has_column("nope", "email") is False


def test_negative_result_expires_so_migration_applies_without_restart(features, monkeypatch):
    assert features.has_table("late_table") is False
    db.session.execute(text("CREATE TABLE late_table (id INTEGER)"))
    db.session.commit()
    try:
        assert features.has_table("late_table") is False  # còn trong thời gian nhớ
        monkeypatch.setattr(schema_features, "NEGATIVE_TTL_S", 0)
        schema_features._absent.clear()
        assert features.has_table("late_table") is True
        db.session.execute(text("DROP TABLE late_table"))
        db.session.commit()
        assert features.has_table("late_table") is True  # đã thấy có thì nhớ mãi
    finally:
        db.session.execute(text("DROP TABLE IF EXISTS late_table"))
        db.session.commit()


def test_missing_optional_schema_warns_once_and_is_reported(features, caplog):
    with caplog.at_level(logging.WARNING, logger="classbridge.schema"):
        assert features.has_table("class_roster_students") is False
        assert features.has_table("class_roster_students") is False
    warnings = [r for r in caplog.records if "class_roster_students" in r.getMessage()]
    assert len(warnings) == 1
    assert "008_class_roster" in warnings[0].getMessage()
    assert "008_class_roster" in features.missing_migrations()


def test_unknown_table_does_not_warn(features, caplog):
    with caplog.at_level(logging.WARNING, logger="classbridge.schema"):
        features.has_table("some_unrelated_table")
    assert not caplog.records
