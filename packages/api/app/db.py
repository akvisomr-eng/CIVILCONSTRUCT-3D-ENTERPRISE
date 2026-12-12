"""Database layer.

Uses SQLAlchemy. Defaults to a local SQLite file so the platform runs with no
external services, but honours a ``DATABASE_URL`` environment variable so it can
target PostgreSQL (including Supabase) in production with the same schema. Large
CAD/BIM blobs, meshes, point clouds and reports would be stored in object
storage with metadata/references kept here.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from sqlalchemy import (
    Column, DateTime, Integer, String, Text, create_engine,
)
from sqlalchemy.orm import Session, declarative_base, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./civilconstruct.db")

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=_connect_args, future=True)
Base = declarative_base()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False, index=True)
    owner = Column(String, default="demo", index=True)
    dimension = Column(String, default="2D")
    data = Column(Text, nullable=False)          # JSON: model dict + metadata
    version = Column(Integer, default=1)
    parent_id = Column(String, nullable=True)    # for version/clone tracking
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)

    def to_summary(self) -> dict:
        return {
            "id": self.id, "name": self.name, "owner": self.owner,
            "dimension": self.dimension, "version": self.version,
            "parent_id": self.parent_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
