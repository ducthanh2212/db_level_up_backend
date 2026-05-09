from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config import settings

# Thêm ssl_args khi kết nối TiDB Cloud
connect_args = {"ssl": {"ssl_mode": "VERIFY_IDENTITY"}} if settings.db_ssl else {}

engine = create_engine(
    settings.sqlalchemy_database_uri,
    pool_pre_ping=True,
    connect_args=connect_args,   # ← thêm dòng này
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()