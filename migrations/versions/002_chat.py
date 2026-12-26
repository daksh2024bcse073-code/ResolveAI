from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    pk = (
        "SERIAL PRIMARY KEY"
        if op.get_bind().dialect.name == "postgresql"
        else "INTEGER PRIMARY KEY"
    )
    for col in [
        "resolved_at TIMESTAMP",
        "resolver INTEGER REFERENCES users(id)",
        "rating INTEGER",
    ]:
        op.execute("ALTER TABLE tickets ADD COLUMN " + col)
    op.execute(
        f"""CREATE TABLE messages(id {pk}, ticket INTEGER NOT NULL REFERENCES tickets(id),
      sender INTEGER NOT NULL REFERENCES users(id), agent INTEGER NOT NULL, body TEXT NOT NULL,
      created TIMESTAMP DEFAULT CURRENT_TIMESTAMP, seen INTEGER DEFAULT 0)"""
    )
    op.execute("CREATE INDEX msg_ticket ON messages(ticket,id)")
    op.execute(
        f"""CREATE TABLE questions(id {pk},org INTEGER NOT NULL REFERENCES organizations(id),
      uid INTEGER NOT NULL REFERENCES users(id),question TEXT,mode TEXT,tokens INTEGER,helpful INTEGER,
      created TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"""
    )
    op.execute("CREATE INDEX questions_org ON questions(org)")


def downgrade():
    raise RuntimeError("Restore your backup to preserve conversations")
