"""Alembic setup. The database address comes from DATABASE_URL (environment or .env)."""

import os
import sys
from pathlib import Path

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
url = os.environ.get("DATABASE_URL", "")
if not url:
    sys.exit("Missing in .env: DATABASE_URL (run scripts/local_db.py start)")
engine = create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1))
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
