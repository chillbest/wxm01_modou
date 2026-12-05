import importlib.util
from unittest.mock import Mock
from datetime import datetime, timezone
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from modou.models import Base, DataSource
from test_gpc_schema import connection

@pytest.mark.parametrize('backend', ['sqlite', 'postgres'])
def test_collection_constraints(backend, request):
    engine = None
    if backend == 'postgres':
        conn = request.getfixturevalue('connection')
    else:
        engine = create_engine('sqlite://')
        Base.metadata.create_all(engine)
        conn = engine.connect()
    try:
        with Session(bind=conn, join_transaction_mode='create_savepoint') as session:
            stamp = datetime(2026, 11, 19, tzinfo=timezone.utc)
            source = DataSource(file_name='one.txt', post_id='123', post_modified_at=stamp)
            session.add(source)
            session.flush()
            assert source.parse_status == '未解析'
            for state in ['解析中', '已解析']:
                source.parse_status = state
                session.flush()
            for values in [dict(post_id='123', post_modified_at=stamp), dict(post_id='123', post_modified_at=datetime(2026,11,20,tzinfo=timezone.utc)), dict(post_id='123'), dict(parse_status='错误')]:
                with pytest.raises(IntegrityError):
                    with session.begin_nested():
                        session.add(DataSource(file_name='rejected.txt', **values))
                        session.flush()
            session.add_all([DataSource(file_name='manual'), DataSource(file_name='manual'),
                             DataSource(file_name='two.txt', post_id='456', post_modified_at=datetime(2026,11,20,tzinfo=timezone.utc))])
            session.flush()
            session.rollback()
    finally:
        if engine:
            conn.close()
            engine.dispose()

@pytest.mark.parametrize('database', ['modou', 'modou_test'])
def test_migration_guard(database):
    spec = importlib.util.spec_from_file_location('collection_migration', 'migrations/versions/0019_source_collection.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.op = Mock()
    module.op.get_bind.return_value.scalar.return_value = database
    if database == 'modou':
        with pytest.raises(RuntimeError): module.upgrade()
        module.op.add_column.assert_not_called()
    else:
        module.upgrade()
        assert module.op.add_column.call_count == 7
        assert module.op.alter_column.call_count == 1
