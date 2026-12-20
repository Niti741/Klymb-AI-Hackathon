from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import get_settings

settings = get_settings()

connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    if settings.database_url.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def apply_sqlite_v2_migrations():
    """Safely adds V2 columns to pre-existing SQLite tables without losing existing records."""
    if not settings.database_url.startswith("sqlite"):
        return
    alterations = {
        "users": [
            ("phone", "VARCHAR(40)"),
            ("organization", "VARCHAR(150)"),
            ("avatar_url", "VARCHAR(500)"),
            ("preferences", "JSON DEFAULT '{}' NOT NULL"),
            ("must_change_password", "BOOLEAN DEFAULT 0 NOT NULL"),
            ("needs_onboarding", "BOOLEAN DEFAULT 0 NOT NULL"),
            ("festival_id", "INTEGER"),
            ("last_login_at", "DATETIME"),
        ],
        "festivals": [
            ("festival_date", "VARCHAR(40)"),
            ("currency", "VARCHAR(10) DEFAULT 'INR' NOT NULL"),
            ("event_categories", "JSON DEFAULT '[]' NOT NULL"),
            ("is_demo", "BOOLEAN DEFAULT 0 NOT NULL"),
            ("owner_user_id", "INTEGER"),
        ],
        "volunteers": [
            ("user_id", "INTEGER"),
            ("phone", "VARCHAR(40)"),
            ("department", "VARCHAR(80) DEFAULT 'Operations'"),
            ("responsibilities", "TEXT"),
            ("account_status", "VARCHAR(30) DEFAULT 'No Account' NOT NULL"),
        ],
    }
    with engine.begin() as conn:
        for table, cols in alterations.items():
            res = conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            if not res:
                continue
            existing_cols = {row[1] for row in res}
            for col_name, col_def in cols:
                if col_name not in existing_cols:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")

