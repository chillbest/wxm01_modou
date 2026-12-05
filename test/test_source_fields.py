"""Source rename preserves batch identity, values and legacy draft inputs."""
import importlib.util
from unittest.mock import Mock
from datetime import datetime, timezone
import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session
from modou.models import Base, DataSource
from modou.observations import get_or_create_source
from test_gpc_schema import connection


def test_postgres_source_roundtrip(connection):
    stamp = datetime(2026, 11, 19, tzinfo=timezone.utc)
    with Session(bind=connection) as session:
        source = get_or_create_source(session, 'https://example.com/old', review_batch_id='ab12cd34', parse_at=stamp)
        session.flush()
        identity = source.sources_id
        session.expire_all()
        source = get_or_create_source(session, 'https://example.com/old', review_batch_id='ab12cd34', parse_at=stamp)
        assert source.sources_id == identity
        assert source.file_name == 'https://example.com/old' and source.parse_at == stamp
        manual = get_or_create_source(session)
        assert manual.file_name == '手动插入' and manual.parse_at is not None


def test_source_columns_and_batch_reuse():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    names = {c['name'] for c in inspect(engine).get_columns('data_source')}
    assert {'file_name', 'parse_at'} <= names
    assert not {'source_path', 'recorded_at'} & names
    stamp = datetime(2026, 11, 19, tzinfo=timezone.utc)
    with Session(engine) as session, session.begin():
        source = get_or_create_source(session, 'uploads/old.txt', review_batch_id='1234abcd', parse_at=stamp)
        again = get_or_create_source(session, 'uploads/old.txt', review_batch_id='1234abcd', parse_at=stamp)
        assert again is source
        assert source.file_name == 'uploads/old.txt' and source.parse_at == stamp
        assert session.scalar(select(DataSource.file_name)) == 'uploads/old.txt'
    engine.dispose()


@pytest.mark.parametrize('database', ['modou', 'modou_test'])
def test_migration_database_guard_and_renames(database):
    spec = importlib.util.spec_from_file_location('source_fields', 'migrations/versions/0018_source_fields.py')
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    migration.op = Mock()
    migration.op.get_bind.return_value.scalar.return_value = database
    if database != 'modou_test':
        with pytest.raises(RuntimeError):
            migration.upgrade()
        migration.op.alter_column.assert_not_called()
    else:
        migration.upgrade()
        assert migration.op.alter_column.call_count == 2
        migration.op.alter_column.assert_any_call('data_source', 'source_path', new_column_name='file_name')
        migration.op.alter_column.assert_any_call('data_source', 'recorded_at', new_column_name='parse_at')
