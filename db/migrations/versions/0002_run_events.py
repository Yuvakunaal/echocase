"""The append-only diary of every agent step."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE run_events (
            case_id text NOT NULL,
            run_id text NOT NULL,
            sequence integer NOT NULL,
            role text NOT NULL,
            kind text NOT NULL,
            payload jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (run_id, sequence)
        )
    """)
    op.execute("""
        CREATE TRIGGER run_events_are_permanent BEFORE UPDATE OR DELETE ON run_events
            FOR EACH ROW EXECUTE FUNCTION forbid_change()
    """)


def downgrade() -> None:
    op.execute("DROP TABLE run_events")
