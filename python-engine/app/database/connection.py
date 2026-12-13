"""Database engine. Supabase notes:
- Runtime (DATABASE_URL): use the pooled connection string (port 6543, transaction mode).
  Prepared statements are disabled because the transaction pooler does not support them.
- Migrations (MIGRATION_DATABASE_URL): use the direct connection (port 5432).
"""
from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def make_engine(url: str | None = None):
    url = url or os.environ["DATABASE_URL"]
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, connect_args={"prepare_threshold": None})


def make_session_factory(engine):
    return sessionmaker(engine, expire_on_commit=False)
