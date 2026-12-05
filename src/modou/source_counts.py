"""Reconcile entry counts, never increment on retries or count aliases/quotes."""
from datetime import date, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session
from .observations import bound_txt_source, get_or_create_source
from .blacklist import is_blacklisted
from .models import DataSource


def bind_txt_source(conn, batch):
    if conn.dialect.name == 'postgresql':
        conn.execute(text('LOCK TABLE data_source IN SHARE ROW EXCLUSIVE MODE'))
    matches = conn.scalars(select(DataSource.sources_id).where(
        DataSource.file_name == batch['filename'],
        DataSource.post_id.is_not(None),
        DataSource.parse_status.is_distinct_from('采集内容Error'),
    ).limit(2)).all()
    batch['txt_source_id'] = matches[0] if len(matches) == 1 else None
    if len(matches) != 1:
        reason = '存在多条同名有效来源' if matches else '找不到同名有效来源'
        batch['source_issue'] = f'{reason}，请确认原来源后重新上传；当前批次不可入库'
    else:
        batch.pop('source_issue', None)


def batch_progress(batch, *, committed=()):
    rows = batch['rows']
    total = batch.get('total_rows', len(rows) if batch['state'] == 'ready' else None)
    imported = sum(bool(row.get('imported') or row.get('already_imported') or index in committed)
                   for index, row in enumerate(rows))
    return dict(imported_count=imported, total_rows=total,
                fully_imported=batch['state'] == 'ready' and imported > 0 and imported == total)


def sync_counts(conn, batch, *, committed=(), txt_parse_status=None):
    if batch.get('preview'):
        return
    rows = batch['rows']
    total = batch.get('total_rows')
    if batch.get('state') == 'ready':
        total = len(rows)
    if total is None and txt_parse_status is None:
        return  # No counts or parse status to publish yet.
    if 'txt_source_id' in batch and batch['txt_source_id'] is None:
        return
    banned = sum(is_blacklisted(row) and not row.get('imported') for row in rows)
    imported = sum(not (is_blacklisted(row) and not row.get('imported')) and
                   bool(row.get('imported') or row.get('already_imported') or i in committed)
                   for i, row in enumerate(rows))
    with Session(bind=conn) as session:
        day = batch.get('review_date') or next((r.get('quote', {}).get('published_at') for r in rows if r.get('quote', {}).get('published_at')), None)
        if 'txt_source_id' in batch:
            if conn.dialect.name == 'postgresql':
                conn.execute(text('LOCK TABLE data_source IN SHARE ROW EXCLUSIVE MODE'))
            source = bound_txt_source(session, batch)
            if txt_parse_status == '解析中':
                source.review_batch_id = batch['id']
            elif source.review_batch_id != batch['id']:
                return  # A newer parse owns the source's status and counters.
        else:
            source = get_or_create_source(session, batch['source_path'],
                                          review_batch_id=batch['id'], parse_at=batch['created_at'])
        if source.published_at is None and day:
            source.published_at = date.fromisoformat(day) if isinstance(day, str) else day
        if total is not None:
            source.count_total = total
            source.count_imported = imported
            source.count_ban = banned
        if txt_parse_status is not None:
            source.parse_status = txt_parse_status
        if txt_parse_status == '已解析':
            source.parse_at = datetime.fromisoformat(batch['parse_finished_at'])
        if batch_progress(batch, committed=committed)['fully_imported']:
            source.parse_status = '完全入库'
        elif batch['state'] == 'ready' and source.parse_status == '完全入库':
            source.parse_status = '已解析'
        session.flush()
