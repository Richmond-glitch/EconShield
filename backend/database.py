"""
EconShield – Database configuration module.
Provides the SQLAlchemy engine, session factory, and declarative Base.
"""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is not set. "
        "Create a .env file in the backend directory with:\n"
        "  DATABASE_URL=mysql+pymysql://root:econshield123@localhost:3306/econshield_db"
    )

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,  # reconnect on stale connections
    pool_size=10,  # max persistent connections
    max_overflow=20,  # extra connections under load
    echo=False,  # set True for SQL query logging during dev
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency – yields a DB session and ensures cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
