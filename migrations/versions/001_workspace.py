import secrets
from alembic import op
from sqlalchemy import inspect, text

revision = "001"
down_revision = None


def upgrade():
    db = op.get_bind()
    pg = db.dialect.name == "postgresql"
    pk = "SERIAL PRIMARY KEY" if pg else "INTEGER PRIMARY KEY"
    vector = "vector(384)" if pg else "TEXT"
    if pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(
        f"CREATE TABLE organizations(id {pk}, name TEXT NOT NULL, invite TEXT UNIQUE NOT NULL)"
    )
    legacy = inspect(db).has_table("users")
    if legacy:
        db.execute(
            text("INSERT INTO organizations(name,invite) VALUES ('Northstar',:invite)"),
            dict(invite=secrets.token_urlsafe(18)),
        )
        for table in ("users", "tickets", "articles"):
            op.execute(f"ALTER TABLE {table} ADD COLUMN org INTEGER NOT NULL DEFAULT 1")
    else:
        org = "org INTEGER NOT NULL REFERENCES organizations(id)"
        op.execute(
            f"CREATE TABLE users(id {pk},email TEXT UNIQUE NOT NULL,name TEXT,digest TEXT,role TEXT,{org})"
        )
        op.execute(
            "CREATE TABLE sessions(sid TEXT PRIMARY KEY,uid INTEGER REFERENCES users(id),expires BIGINT)"
        )
        op.execute(
            f"CREATE TABLE tickets(id {pk},name TEXT,question TEXT,status TEXT DEFAULT 'Open',reply TEXT DEFAULT '',created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,owner INTEGER REFERENCES users(id),{org})"
        )
        op.execute(f"CREATE TABLE articles(id {pk},title TEXT,body TEXT,{org})")
    for table in ("users", "tickets", "articles"):
        op.execute(f"CREATE INDEX {table}_org ON {table}(org)")
    op.execute(
        f"""CREATE TABLE chunks(id {pk},article INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
               part INTEGER NOT NULL,body TEXT NOT NULL,embedding {vector} NOT NULL, UNIQUE(article,part))"""
    )


def downgrade():
    raise RuntimeError("Restore the pre-upgrade backup to preserve tenant ownership")
