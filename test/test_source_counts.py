import copy
import importlib.util
from unittest.mock import Mock
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError
from modou.models import Base, DataSource, GameAlias, GameProductConfig, PriceRecord
from modou.source_counts import batch_progress, sync_counts
from modou.blacklist import mark_blacklisted, add_alias
from modou.web import service
from modou.web.store import Store
from test_web_app import row, tmp_path
from test_gpc_schema import connection

@pytest.fixture
def db(monkeypatch):
    e = create_engine('sqlite://')
    Base.metadata.create_all(e)
    with e.begin() as c:
        c.execute(text('CREATE TABLE alembic_version(version_num TEXT)'))
        c.execute(text("INSERT INTO alembic_version VALUES ('0020')"))
    monkeypatch.setattr(service, 'engine_for', lambda _: e)
    monkeypatch.setattr(service, 'read_config', lambda: {})
    monkeypatch.setattr(service, 'guard', lambda _: None)
    monkeypatch.setattr(e, 'dispose', lambda: None)
    return e

def batch(rows=None):
    return dict(id='abcd1234', source_path='uploads/test.txt', created_at='2026-11-20T00:00:00+00:00',
                state='ready', rows=rows if rows is not None else [row()])

def counts(db):
    with db.connect() as c:
        return c.execute(select(DataSource.count_total, DataSource.count_imported, DataSource.count_ban)
                         .where(DataSource.review_batch_id == 'abcd1234')).one()

def test_counts_reconcile_repeats_blacklist_and_empty(db):
    b = batch([row(), row(), row()])
    mark_blacklisted(b['rows'][0]); mark_blacklisted(b['rows'][1])
    b['rows'][2]['already_imported'] = True
    for _ in range(2):
        with db.begin() as c: sync_counts(c, b)
    assert counts(db) == (3, 1, 2)
    b['rows'] = []
    with db.begin() as c: sync_counts(c, b)
    assert counts(db) == (0, 0, 0)

@pytest.mark.parametrize('values', [(-1, None, None), (1, -1, None), (1, None, -1), (2, 2, 1)])
def test_constraints(db, values):
    with pytest.raises(IntegrityError):
        with db.begin() as c:
            c.execute(DataSource.__table__.insert().values(file_name='bad', count_total=values[0],
                       count_imported=values[1], count_ban=values[2]))

def test_import_atomic_retry_and_reparse_keeps_progress(db):
    b = batch(); b['rows'][0]['selected'] = True
    with db.begin() as c: sync_counts(c, b)
    assert counts(db) == (1, 0, 0)
    service.commit_batch(b)
    assert counts(db) == (1, 1, 0)
    service.refresh_duplicates(b)
    with db.begin() as c: sync_counts(c, b)
    assert counts(db) == (1, 1, 0)
    with db.connect() as c: assert c.scalar(select(text('count(*)')).select_from(PriceRecord)) == 1
    with db.connect() as c: assert c.scalar(select(DataSource.parse_status)) == '完全入库'

def test_failure_rolls_back_counts_and_business(db, monkeypatch):
    b = batch(); b['rows'][0]['selected'] = True
    with db.begin() as c: sync_counts(c, b)
    original = service.sync_counts
    def fail(c, b, **kw):
        original(c, b, **kw)
        raise RuntimeError('rollback')
    monkeypatch.setattr(service, 'sync_counts', fail)
    with pytest.raises(RuntimeError): service.commit_batch(b)
    assert counts(db) == (1, 0, 0)
    assert not b['rows'][0]['imported']
    with db.connect() as c: assert c.scalar(select(text('count(*)')).select_from(PriceRecord)) == 0

def test_blacklist_manual_and_refresh_existing(db):
    b = batch([row(), row()])
    service.blacklist_row(b, 0, dict(text=b['rows'][0]['raw_name'], row_revision=0))
    assert counts(db) == (2, 0, 2)
    service.refresh_duplicates(b)
    assert counts(db) == (2, 0, 2)

def test_preview_and_unknown_failed_parse_dont_create_source(db):
    for b in [dict(batch(), preview=True), dict(batch(), state='failed')]:
        with db.begin() as c: sync_counts(c, b)
    with db.connect() as c: assert c.scalar(select(text('count(*)')).select_from(DataSource)) == 0

@pytest.mark.parametrize("total", [0, 1])
def test_parse_completion_zero_and_blacklist(db, monkeypatch, tmp_path, total):
    with db.begin() as c:
        c.execute(DataSource.__table__.insert().values(file_name='test.txt', post_id='123'))
    monkeypatch.setattr(service, 'LocalDump', lambda _: None)
    monkeypatch.setattr(service, 'read_note', lambda _: '')
    monkeypatch.setattr(service, 'ai_client', lambda _: None)
    def build(*args, on_row, on_total, **kw):
        on_total(total)
        if not total: return
        r = row(); r['stage_hits'] = {'alias': dict(r['final'], gpc_id=-1)}
        on_row(r)
    monkeypatch.setattr(service, 'build_review', build)
    store = Store(tmp_path / 'counts')
    b = batch(); b.update(rows=[], state='queued', filename='test.txt')
    store.write(b)
    service.parse_job(store, b['id'], 'test.txt', 'unused')
    assert store.read(b['id'])['state'] == 'ready'
    assert counts(db) == (total, 0, total)
    with db.connect() as c:
        assert c.execute(select(DataSource.file_name, DataSource.parse_status)).one() == (
            'test.txt', '完全入库' if total else '已解析')


def test_fully_imported_matches_home_and_keeps_blacklist_count_separate(db):
    b = batch([row(), row()])
    mark_blacklisted(b['rows'][0])
    with db.begin() as c:
        sync_counts(c, b)
        assert c.scalar(select(DataSource.parse_status)) != '完全入库'
        b['rows'][1]['already_imported'] = True
        assert batch_progress(b) == dict(imported_count=2, total_rows=2, fully_imported=True)
        sync_counts(c, b)
        assert c.scalar(select(DataSource.parse_status)) == '完全入库'
        b['rows'][1]['already_imported'] = False
        sync_counts(c, b)
        assert c.scalar(select(DataSource.parse_status)) == '已解析'
        assert not batch_progress(dict(b, state='failed'), committed={1})['fully_imported']
    assert counts(db) == (2, 0, 1)


@pytest.mark.parametrize('case', ['complete', 'partial_failure', 'ambiguous', 'unmatched', 'url'])
def test_parse_status_tracks_only_completed_txt(db, monkeypatch, tmp_path, case):
    filename = '11.19｜Ps好价光盘（重采1）.txt'
    old = dict(file_name='11.19｜Ps好价光盘.txt', post_id='123', parse_status='采集内容Error')
    retry = dict(file_name=filename, post_id='123', parse_status='未解析')
    candidates = [retry] if case != 'unmatched' else []
    if case == 'ambiguous':
        candidates.append(dict(retry, post_id='456'))
    with db.begin() as c:
        c.execute(DataSource.__table__.insert(), [old, *candidates])

    def statuses():
        with db.connect() as c:
            return c.execute(select(DataSource.parse_status).where(DataSource.post_id.is_not(None))
                             .order_by(DataSource.sources_id)).scalars().all()

    active = '解析中' if case in ('complete', 'partial_failure') else '未解析'
    fail_after_partial = case == 'partial_failure'

    def review_status(review):
        with db.connect() as c:
            return c.scalar(select(DataSource.parse_status).where(DataSource.review_batch_id == review['id']))

    def build(*args, on_row, on_total, **kw):
        assert statuses() == ['采集内容Error'] + [active] * len(candidates)
        assert review_status(review) == ('解析中' if active == '解析中' else None)
        on_total(11)
        for _ in range(10):
            on_row(row())
        assert statuses() == ['采集内容Error'] + [active] * len(candidates)
        if fail_after_partial:
            raise ValueError('simulated parse failure')
        on_row(row())

    monkeypatch.setattr(service, 'LocalDump', lambda _: None)
    monkeypatch.setattr(service, 'read_note', lambda _: '')
    monkeypatch.setattr(service, 'ai_client', lambda _: None)
    monkeypatch.setattr(service, 'build_review', build)
    store = Store(tmp_path / 'batches')
    monkeypatch.setattr(service, 'prepare_bound_row', lambda draft, values: draft)
    source_path = 'https://example.test/note' if case == 'url' else 'uploads/hash/safe.txt'
    review = store.create(filename, source_path)
    assert statuses() == ['采集内容Error'] + ['未解析'] * len(candidates)
    service.parse_job(store, review['id'], 'test.txt', 'unused')

    result = store.read(review['id'])
    assert result['state'] == ('failed' if case == 'partial_failure' else 'ready')
    assert len(result['rows']) == (10 if case == 'partial_failure' else 11)
    expected = '已解析' if case == 'complete' else active
    assert statuses() == ['采集内容Error'] + [expected] * len(candidates)
    assert review_status(review) == {'complete': '已解析', 'partial_failure': '解析中', 'url': '未解析'}.get(case)

    if case != 'url':
        with db.connect() as c:
            assert c.scalar(select(text('count(*)')).select_from(DataSource)) == 1 + len(candidates)

    if case in ('ambiguous', 'unmatched'):
        assert result['txt_source_id'] is None and result['source_issue']
        result['rows'][0]['selected'] = True
        with pytest.raises(ValueError, match='确认原来源'):
            service.commit_batch(result)

    if case == 'complete':
        source_id = result['txt_source_id']
        result.update(filename='历史上传时的文件名.txt', txt_source_filename=filename)
        result['rows'][0]['selected'] = True
        service.commit_batch(result)
        with db.begin() as c:
            assert c.scalar(select(PriceRecord.sources_id)) == source_id
            assert c.scalar(select(DataSource.parse_at).where(DataSource.sources_id == source_id)) is not None
            c.execute(GameProductConfig.__table__.insert().values(
                gpc_id=-1, name_zh='【黑名单占位】', platform='blacklist', sources_id=source_id))
            add_alias(c, '黑名单测试', result)
            assert c.scalar(select(GameAlias.sources_id).where(GameAlias.gpc_id == -1)) == source_id
            assert c.scalar(select(text('count(*)')).select_from(DataSource)) == 2

    if case == 'partial_failure':
        failed_review = review
        review = store.create(filename, source_path)
        fail_after_partial = False
        service.parse_job(store, review['id'], 'test.txt', 'unused')
        assert store.read(review['id'])['state'] == 'ready'
        assert statuses() == ['采集内容Error', '已解析']
        assert review_status(review) == '已解析'
        assert review_status(failed_review) is None
        assert store.read(review['id'])['txt_source_id'] == result['txt_source_id']
        service.refresh_duplicates(result)
        with db.connect() as c:
            assert c.scalar(select(DataSource.count_total).where(DataSource.sources_id == result['txt_source_id'])) == 11
            assert c.scalar(select(text('count(*)')).select_from(DataSource)) == 2


@pytest.mark.parametrize('database', ['modou', 'modou_test'])
def test_migration_guard(database):
    spec = importlib.util.spec_from_file_location('counts_migration', 'migrations/versions/0020_source_counts.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.op = Mock(); m.op.get_bind.return_value.scalar.return_value = database
    if database == 'modou':
        with pytest.raises(RuntimeError): m.upgrade()
        m.op.add_column.assert_not_called()
    else:
        m.upgrade(); assert m.op.add_column.call_count == 3


def test_postgres_counts_contract(connection):
    b = batch([row(), row()]); mark_blacklisted(b['rows'][0])
    b['rows'][1]['already_imported'] = True
    sync_counts(connection, b)
    assert connection.execute(select(DataSource.count_total, DataSource.count_imported, DataSource.count_ban)).one() == (2, 1, 1)
    with pytest.raises(IntegrityError):
        with connection.begin_nested():
            connection.execute(text('UPDATE data_source SET count_ban=2'))
