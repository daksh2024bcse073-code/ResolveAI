from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text, event


def open_database(url):
    engine = create_engine(url, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def fk(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")

    with engine.begin() as db:
        config = Config()
        config.set_main_option("script_location", "migrations")
        config.attributes["connection"] = db
        command.upgrade(config, "head")
    return engine


def run(db, sql, **params):
    return db.execute(text(sql), params)
