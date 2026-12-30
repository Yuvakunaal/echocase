"""Lessons, their approvals, publication and withdrawal."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLES = ("lessons", "lesson_approvals", "lesson_revocations")


def upgrade() -> None:
    op.execute("""
        CREATE TABLE lessons (
            lesson_id text NOT NULL,
            version integer NOT NULL,
            content jsonb NOT NULL,
            text text NOT NULL,
            content_hash text NOT NULL,
            run_id text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (lesson_id, version)
        );
        CREATE TABLE lesson_approvals (
            lesson_id text NOT NULL,
            version integer NOT NULL,
            content_hash text NOT NULL,
            approver text NOT NULL,
            approved boolean NOT NULL,
            decided_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (lesson_id, version),
            FOREIGN KEY (lesson_id, version) REFERENCES lessons
        );
        CREATE TABLE lesson_revocations (
            lesson_id text NOT NULL,
            version integer NOT NULL,
            revoked_by text NOT NULL,
            reason text NOT NULL,
            revoked_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (lesson_id, version),
            FOREIGN KEY (lesson_id, version) REFERENCES lessons
        );
        CREATE TABLE lesson_outbox (
            lesson_id text NOT NULL,
            version integer NOT NULL,
            state text NOT NULL CHECK (state IN ('added', 'promoted', 'verified')),
            memory_id text NOT NULL,
            updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (lesson_id, version),
            FOREIGN KEY (lesson_id, version) REFERENCES lessons
        );
        CREATE TABLE lesson_uses (
            lesson_id text NOT NULL,
            version integer NOT NULL,
            run_id text NOT NULL,
            PRIMARY KEY (lesson_id, version, run_id),
            FOREIGN KEY (lesson_id, version) REFERENCES lessons
        )
    """)
    for table in TABLES:
        op.execute(
            f"CREATE TRIGGER {table}_are_permanent BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION forbid_change()")


def downgrade() -> None:
    op.execute("DROP TABLE lesson_uses, lesson_outbox, lesson_revocations, "
               "lesson_approvals, lessons")
