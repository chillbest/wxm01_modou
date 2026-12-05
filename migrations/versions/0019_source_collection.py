"""Add collection metadata without classifying historical sources."""
from alembic import op
import sqlalchemy as sa
revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None

def upgrade():
    if op.get_bind().scalar(sa.text('SELECT current_database()')) != 'modou_test':
        raise RuntimeError('0019仅允许modou_test')
    op.execute("SET LOCAL lock_timeout = '10s'")
    for name in ('post_id', 'title', 'author_name', 'post_url', 'parse_status'):
        op.add_column('data_source', sa.Column(name, sa.Text(), nullable=True))
    for name in ('post_modified_at', 'collected_at'):
        op.add_column('data_source', sa.Column(name, sa.DateTime(timezone=True), nullable=True))
    op.alter_column('data_source', 'parse_status', server_default=sa.text("'未解析'"))
    op.create_unique_constraint('uq_source_post_version', 'data_source', ['post_id', 'post_modified_at'])
    op.create_check_constraint('ck_source_parse_status', 'data_source', "parse_status IN ('未解析', '解析中', '已解析')")

def downgrade():
    raise RuntimeError('来源字段回退须独立确认')
