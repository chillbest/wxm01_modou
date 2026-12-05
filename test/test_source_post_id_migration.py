import importlib.util
from unittest.mock import Mock
import pytest


@pytest.mark.parametrize('database,duplicates,allowed', [('modou', 0, False), ('modou_test', 1, False), ('modou_test', 0, True)])
def test_post_id_migration_guards(database, duplicates, allowed):
    spec = importlib.util.spec_from_file_location('post_id_migration', 'migrations/versions/0021_source_post_id.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.op = Mock()
    module.op.get_bind.return_value.scalar.side_effect = [database, duplicates]
    if allowed:
        module.upgrade()
        module.op.drop_constraint.assert_called_once_with('uq_source_post_version', 'data_source', type_='unique')
        module.op.create_unique_constraint.assert_called_once_with('uq_source_post_id', 'data_source', ['post_id'])
    else:
        with pytest.raises(RuntimeError):
            module.upgrade()
        module.op.drop_constraint.assert_not_called()
        module.op.create_unique_constraint.assert_not_called()
