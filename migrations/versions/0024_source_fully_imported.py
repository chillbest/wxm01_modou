"""Allow fully imported sources without changing post deduplication."""
from alembic import op
import sqlalchemy as sa

revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().scalar(sa.text('SELECT current_database()')) not in ('modou', 'modou_test'):
        raise RuntimeError('0024仅允许modou或modou_test')
    op.execute("SET LOCAL lock_timeout = '10s'")
    op.drop_constraint('ck_source_parse_status', 'data_source', type_='check', schema='public')
    op.create_check_constraint(
        'ck_source_parse_status', 'data_source',
        "parse_status IN ('未解析', '解析中', '已解析', '完全入库', '采集内容Error')", schema='public',
    )


def downgrade():
    raise RuntimeError('降级前须独立核对并处理完全入库记录')
