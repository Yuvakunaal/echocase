"""Append-only record of what each step received and produced."""

from psycopg import Connection
from psycopg.types.json import Jsonb


class MemoryDiary:
    def __init__(self):
        self.events: list[dict] = []

    def add(self, case_id: str, run_id: str, role: str, kind: str, payload: dict) -> None:
        self.events.append({
            "sequence": len(self.events) + 1, "case_id": case_id, "run_id": run_id,
            "role": role, "kind": kind, "payload": payload,
        })


class PostgresDiary:
    def __init__(self, connection: Connection):
        self.connection = connection

    def add(self, case_id: str, run_id: str, role: str, kind: str, payload: dict) -> None:
        self.connection.execute(
            "INSERT INTO run_events (case_id, run_id, sequence, role, kind, payload) "
            "SELECT %s, %s, coalesce(max(sequence), 0) + 1, %s, %s, %s "
            "FROM run_events WHERE run_id = %s",
            (case_id, run_id, role, kind, Jsonb(payload), run_id),
        )
        self.connection.commit()  # saved at once, so a crash cannot lose it

    def read(self, run_id: str) -> list[dict]:
        rows = self.connection.execute(
            "SELECT sequence, role, kind, payload FROM run_events WHERE run_id = %s "
            "ORDER BY sequence", (run_id,)).fetchall()
        return [dict(zip(("sequence", "role", "kind", "payload"), r, strict=True)) for r in rows]
