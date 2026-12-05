from unittest.mock import Mock

import pytest

from modou import bangumi_cli, catalog_memory, database, note_review
from modou.web import service


def test_business_entry_points_use_production_connection():
    for module in (bangumi_cli, catalog_memory, note_review, service):
        assert module.engine_for is database.engine_for
        assert module.guard is database.guard
    engine = database.engine_for({"MODOU_TEST_DATABASE_URL": "postgresql+psycopg://test/modou_test"})
    try:
        assert engine.url.database == "modou"
    finally:
        engine.dispose()


@pytest.mark.parametrize("url", [
    "postgresql+psycopg://user@host/modou_test",
    "postgresql+psycopg://user@host/modou?dbname=modou_test",
    "sqlite:///modou",
])
def test_production_url_rejects_other_databases_and_overrides(url):
    with pytest.raises(ValueError, match="正式库"):
        database.database_url({"MODOU_DATABASE_URL": url})


@pytest.mark.parametrize("dbname,version,error", [
    ("modou", "0022", None),
    ("modou", "0023", None),
    ("modou", "0024", None),
    ("modou", "0005", "0022"),
    ("modou_test", "0022", "正式库"),
])
def test_guard_checks_actual_database_and_schema(dbname, version, error):
    conn = Mock()
    conn.scalar.side_effect = [dbname, version]
    if error:
        with pytest.raises(ValueError, match=error):
            database.guard(conn)
    else:
        database.guard(conn)
