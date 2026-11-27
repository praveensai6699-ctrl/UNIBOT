from sqlalchemy import inspect, text

from extensions import db


def migrate_schema():
    inspector = inspect(db.engine)
    if "conversations" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("conversations")}
    if "assistant_slug" not in columns:
        db.session.execute(
            text("ALTER TABLE conversations ADD COLUMN assistant_slug VARCHAR(80) NOT NULL DEFAULT 'general'")
        )
        db.session.execute(
            text("CREATE INDEX IF NOT EXISTS ix_conversations_assistant_slug ON conversations (assistant_slug)")
        )
        db.session.commit()
