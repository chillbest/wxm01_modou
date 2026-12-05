import importlib
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, insert, select, text, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError

from modou.models import ACTIVE_SOURCE, DataSource


def test_failed_attempts_remain_while_only_one_active_source_per_post():
    table = DataSource.__table__
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as conn:
            table.create(conn)

            def add(name, status, post_id="197267478"):
                conn.execute(insert(table).values(file_name=name, post_id=post_id, parse_status=status))

            add("original.txt", None)
            with pytest.raises(IntegrityError):
                add("blocked.txt", "未解析")
            conn.execute(update(table).where(table.c.file_name == "original.txt").values(parse_status="采集内容Error"))
            add("retry.txt", "采集内容Error")
            add("corrected.txt", "未解析")
            conn.execute(update(table).where(table.c.file_name == "corrected.txt").values(parse_status="完全入库"))
            with pytest.raises(IntegrityError):
                add("other-active.txt", "解析中")
            with pytest.raises(IntegrityError):
                add("invalid.txt", "未知状态", post_id="other")
            add("manual-1.txt", None, post_id=None)
            add("manual-2.txt", None, post_id=None)
            assert conn.execute(
                select(table.c.parse_status).where(table.c.post_id == "197267478").order_by(table.c.sources_id)
            ).scalars().all() == ["采集内容Error", "采集内容Error", "完全入库"]
    finally:
        engine.dispose()


def test_migration_targets_test_database_and_matches_model(monkeypatch):
    migration = importlib.import_module("migrations.versions.0023_source_collection_retry")
    op = Mock()
    monkeypatch.setattr(migration, "op", op)
    op.get_bind.return_value.scalar.return_value = "modou"
    with pytest.raises(RuntimeError, match="仅允许modou_test"):
        migration.upgrade()
    op.execute.assert_not_called()
    op.get_bind.return_value.scalar.return_value = "modou_test"
    migration.upgrade()
    assert str(op.create_index.call_args.kwargs["postgresql_where"]) == ACTIVE_SOURCE


@pytest.mark.parametrize('database', ['modou', 'modou_test'])
def test_fully_imported_migration_changes_only_status_constraint(monkeypatch, database):
    migration = importlib.import_module('migrations.versions.0024_source_fully_imported')
    op = Mock()
    monkeypatch.setattr(migration, 'op', op)
    op.get_bind.return_value.scalar.return_value = 'other'
    with pytest.raises(RuntimeError, match='仅允许modou或modou_test'):
        migration.upgrade()
    op.drop_constraint.assert_not_called()
    op.get_bind.return_value.scalar.return_value = database
    migration.upgrade()
    assert '完全入库' in op.create_check_constraint.call_args.args[2]
    op.create_index.assert_not_called()


def test_concurrent_inserts_accept_only_one_active_retry(tmp_path):
    table = DataSource.__table__
    engine = create_engine(URL.create("sqlite", database=str(tmp_path / "retry.db")))
    barrier = Barrier(2, timeout=5)

    def retry(filename):
        statement = sqlite_insert(table).values(
            file_name=filename, post_id="197267478", parse_status="未解析",
        ).on_conflict_do_nothing(index_elements=[table.c.post_id], index_where=text(ACTIVE_SOURCE))
        with engine.begin() as conn:
            barrier.wait()
            return conn.execute(statement).rowcount

    try:
        table.create(engine)
        with engine.begin() as conn:
            conn.execute(insert(table).values(
                file_name="original.txt", post_id="197267478", parse_status="采集内容Error",
            ))
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(retry, ("retry-1.txt", "retry-2.txt"))) == [0, 1]
        with engine.connect() as conn:
            assert conn.execute(select(table.c.parse_status).order_by(table.c.sources_id)).scalars().all() == [
                "采集内容Error", "未解析",
            ]
    finally:
        engine.dispose()
