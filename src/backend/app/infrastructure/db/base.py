import uuid
from datetime import datetime
from sqlalchemy import create_engine, String, DateTime, Column
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Mapped, mapped_column
from geoalchemy2 import Geometry

from app.core.config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    str(settings.database_url),
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=3600,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
