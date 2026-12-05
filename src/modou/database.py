"""Connections and schema validation for the production database."""
from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import make_url

PRODUCTION_DATABASE = "modou"
SCHEMA_VERSION = "0022"
FULLY_IMPORTED_SCHEMA_VERSION = "0024"
COMPATIBLE_SCHEMA_VERSIONS = (SCHEMA_VERSION, "0023", FULLY_IMPORTED_SCHEMA_VERSION)


def database_url(values):
    explicit = values.get("MODOU_DATABASE_URL")
    url = make_url(explicit) if explicit else URL.create(
        "postgresql+psycopg", username="modou", password=values.get("POSTGRES_PASSWORD"),
        host="192.168.1.23", port=15432, database=PRODUCTION_DATABASE,
    )
    if url.drivername != "postgresql+psycopg" or url.database != PRODUCTION_DATABASE or url.query:
        raise ValueError("正式库连接必须使用postgresql+psycopg和modou库名，且不得附加连接参数")
    return url


def engine_for(values, *, read_only=False):
    options = {"dbname": PRODUCTION_DATABASE, "connect_timeout": 8}
    if read_only:
        options["options"] = "-c default_transaction_read_only=on"
    return create_engine(database_url(values), connect_args=options)


def schema_version(connection):
    return connection.scalar(text("SELECT version_num FROM public.alembic_version"))


def guard(connection):
    if connection.scalar(text("SELECT current_database()")) != PRODUCTION_DATABASE:
        raise ValueError("业务程序仅允许连接正式库modou")
    if schema_version(connection) not in COMPATIBLE_SCHEMA_VERSIONS:
        raise ValueError("正式库要求0022、0023或0024结构")
