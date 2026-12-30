"""Print one short code that summarises every row. Same data gives the same code."""

import hashlib
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql

TABLES = (
    "merchants", "policies", "orders", "order_items", "shipments",
    "shipment_allocations", "carrier_events", "refunds", "replacements", "decisions",
)


def main() -> None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    if not os.environ.get("DATABASE_URL"):
        sys.exit("Missing in .env: DATABASE_URL")
    digest, total = hashlib.sha256(), 0
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        connection.execute("SET TIME ZONE 'UTC'")
        for table in TABLES:
            query = sql.SQL("SELECT row_to_json(t)::text FROM {} t").format(sql.Identifier(table))
            for line in sorted(row[0] for row in connection.execute(query)):
                digest.update(f"{table}:{line}\n".encode())
                total += 1
    print(f"{total} rows, fingerprint {digest.hexdigest()[:16]}")


if __name__ == "__main__":
    main()
