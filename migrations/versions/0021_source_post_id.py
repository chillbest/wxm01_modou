"""One collected source per post; modification metadata remains available."""
from alembic import op
import sqlalchemy as sa

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    if conn.scalar(sa.text('SELECT current_database()')) != 'modou_test':
        raise RuntimeError('0021仅允许modou_test')
    op.execute("SET LOCAL lock_timeout = '10s'")
    op.execute('LOCK TABLE data_source IN ACCESS EXCLUSIVE MODE')
    if conn.scalar(sa.text('SELECT count(*) FROM (SELECT post_id FROM data_source '
                           'WHERE post_id IS NOT NULL GROUP BY post_id HAVING count(*) > 1) duplicates')):
        raise RuntimeError('存在重复帖子ID，须先备份并经授权合并；迁移不自动删除来源')
    op.drop_constraint('uq_source_post_version', 'data_source', type_='unique')
    op.create_unique_constraint('uq_source_post_id', 'data_source', ['post_id'])


def downgrade():
    raise RuntimeError('来源唯一约束回退须独立确认')
