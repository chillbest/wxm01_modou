"""Keep failed collection attempts and enforce one active source per post."""
from alembic import op
import sqlalchemy as sa

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

ACTIVE_SOURCE = "post_id IS NOT NULL AND parse_status IS DISTINCT FROM '采集内容Error'"


def upgrade():
    if op.get_bind().scalar(sa.text("SELECT current_database()")) != "modou_test":
        raise RuntimeError("0023仅允许modou_test")
    op.execute("SET LOCAL lock_timeout = '10s'")
    op.execute("LOCK TABLE public.data_source IN ACCESS EXCLUSIVE MODE")
    op.drop_constraint("uq_source_post_id", "data_source", type_="unique", schema="public")
    op.drop_constraint("ck_source_parse_status", "data_source", type_="check", schema="public")
    op.create_check_constraint(
        "ck_source_parse_status", "data_source",
        "parse_status IN ('未解析', '解析中', '已解析', '采集内容Error')", schema="public",
    )
    op.create_index(
        "uq_source_active_post_id", "data_source", ["post_id"], unique=True,
        postgresql_where=sa.text(ACTIVE_SOURCE), schema="public",
    )


def downgrade():
    raise RuntimeError("恢复单帖唯一约束前须独立核对并处理历史采集记录")
