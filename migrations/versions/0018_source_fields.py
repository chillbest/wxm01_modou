"""Rename source columns without rewriting their values."""
from alembic import op
import sqlalchemy as sa

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().scalar(sa.text('SELECT current_database()')) != 'modou_test':
        raise RuntimeError('0018仅允许modou_test')
    op.execute("SET LOCAL lock_timeout = '10s'")
    op.alter_column('data_source', 'source_path', new_column_name='file_name')
    op.alter_column('data_source', 'recorded_at', new_column_name='parse_at')


def downgrade():
    raise RuntimeError('来源字段回退须独立确认')
