"""Read confirmed alias mappings from the production catalog."""
from sqlalchemy import select, text

from .database import engine_for, guard
from .models import GameAlias, GameProductConfig
from .parsing import CatalogEntry


def load_aliases(connection):
    rows = connection.execute(select(GameAlias.alias, GameProductConfig.gpc_id,
                                     GameProductConfig.name_zh, GameProductConfig.name_en).join(
        GameProductConfig, GameProductConfig.gpc_id == GameAlias.gpc_id).where(GameProductConfig.gpc_id != -1)).mappings()
    return [CatalogEntry(name_zh=r['name_zh'], name_en=r['name_en'], aliases=[r['alias']],
                         gpc_id=r['gpc_id']) for r in rows]


def read_catalog(values):
    engine = engine_for(values, read_only=True)
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            guard(connection)
            return load_aliases(connection)
    finally:
        engine.dispose()
