"""Add an optional game summary to GPC in the test database."""
from alembic import op
import sqlalchemy as sa

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def require_test_database():
    if op.get_bind().scalar(sa.text("SELECT current_database()")) != "modou_test":
        raise RuntimeError("0022仅允许modou_test")
    op.execute("SET LOCAL lock_timeout = '10s'")


def upgrade():
    require_test_database()
    op.add_column(
        "game_product_config",
        sa.Column("game_summary", sa.Text(), nullable=True, comment="游戏简介"),
        schema="public",
    )


def downgrade():
    require_test_database()
    op.drop_column("game_product_config", "game_summary", schema="public")
