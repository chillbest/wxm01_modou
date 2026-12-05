"""Source entry counts; historical unknowns remain NULL."""
from alembic import op
import sqlalchemy as sa
revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None

def upgrade():
    if op.get_bind().scalar(sa.text('SELECT current_database()')) != 'modou_test':
        raise RuntimeError('0020仅允许modou_test')
    op.execute("SET LOCAL lock_timeout = '10s'")
    for name in ('count_total', 'count_imported', 'count_ban'):
        op.add_column('data_source', sa.Column(name, sa.Integer(), nullable=True))
    op.create_check_constraint('ck_source_counts_nonnegative', 'data_source', 'count_total >= 0 AND count_imported >= 0 AND count_ban >= 0')
    op.create_check_constraint('ck_source_counts_total', 'data_source', 'count_imported + count_ban <= count_total')

def downgrade():
    raise RuntimeError('来源计数字段回退须独立确认')
