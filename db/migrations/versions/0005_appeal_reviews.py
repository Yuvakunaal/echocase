"""A reviewer's decision on one appeal. One per case, never edited. It moves no money."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE appeal_reviews (
            merchant_id text NOT NULL,
            decision_id text NOT NULL,
            action text NOT NULL CHECK (action IN ('approve', 'reject', 'request_evidence')),
            reason text NOT NULL,
            reviewer text NOT NULL,
            case_version text NOT NULL,
            amount_paise bigint NOT NULL,
            request_key text NOT NULL,
            decided_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (merchant_id, decision_id),
            FOREIGN KEY (merchant_id, decision_id) REFERENCES decisions
        )
    """)
    op.execute(
        "CREATE TRIGGER appeal_reviews_are_permanent BEFORE UPDATE OR DELETE ON appeal_reviews "
        "FOR EACH ROW EXECUTE FUNCTION forbid_change()")


def downgrade() -> None:
    op.execute("DROP TABLE appeal_reviews")
