import importlib
from unittest.mock import Mock

import pytest
from sqlalchemy import Text

from modou.models import GameProductConfig


@pytest.fixture
def migration(monkeypatch):
    module = importlib.import_module("migrations.versions.0022_gpc_game_summary")
    monkeypatch.setattr(module, "op", Mock())
    return module


@pytest.mark.parametrize("operation", ["upgrade", "downgrade"])
def test_migration_rejects_other_databases(migration, operation):
    migration.op.get_bind.return_value.scalar.return_value = "modou"
    with pytest.raises(RuntimeError, match="modou_test"):
        getattr(migration, operation)()
    migration.op.execute.assert_not_called()
    migration.op.add_column.assert_not_called()
    migration.op.drop_column.assert_not_called()


def test_upgrade_matches_model(migration):
    migration.op.get_bind.return_value.scalar.return_value = "modou_test"
    migration.upgrade()

    (table, column), options = migration.op.add_column.call_args
    assert table == "game_product_config"
    assert options == {"schema": "public"}
    assert column.name == "game_summary"
    for definition in (column, GameProductConfig.__table__.c.game_summary):
        assert isinstance(definition.type, Text)
        assert definition.nullable
        assert definition.default is None
        assert definition.server_default is None
        assert definition.comment == "游戏简介"
