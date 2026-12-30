"""Fill the database with the made-up merchant, policy P-03 and three orders.

Safe to run again: rows that already exist are left alone.
"""

import json
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "fixtures" / "seed.json"


def main() -> None:
    load_dotenv(ROOT / ".env")
    if not os.environ.get("DATABASE_URL"):
        sys.exit("Missing in .env: DATABASE_URL (run scripts/local_db.py start)")
    tables = json.loads(SEED.read_text())
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        for table, rows in tables.items():
            added = 0
            for row in rows:
                query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT DO NOTHING").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(map(sql.Identifier, row)),
                    sql.SQL(", ").join(sql.Placeholder() * len(row)),
                )
                values = [Jsonb(v) if isinstance(v, dict) else v for v in row.values()]
                added += connection.execute(query, values).rowcount
            print(f"{table}: {added} added, {len(rows) - added} already there")


if __name__ == "__main__":
    main()
