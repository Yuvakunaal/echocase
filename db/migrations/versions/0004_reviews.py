"""Historical review batches and their one-row-per-decision results."""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE review_batches (
            batch_id text PRIMARY KEY,
            merchant_id text NOT NULL,
            searched integer NOT NULL,
            scope jsonb NOT NULL,
            work jsonb NOT NULL,
            started_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE review_results (
            batch_id text NOT NULL REFERENCES review_batches,
            decision_id text NOT NULL,
            order_id text NOT NULL,
            line_id text NOT NULL,
            data jsonb NOT NULL,
            PRIMARY KEY (batch_id, decision_id),
            UNIQUE (batch_id, order_id, line_id)
        )
    """)
    op.execute(
        "CREATE TRIGGER review_results_are_permanent BEFORE UPDATE OR DELETE ON review_results "
        "FOR EACH ROW EXECUTE FUNCTION forbid_change()")


def downgrade() -> None:
    op.execute("DROP TABLE review_results, review_batches")
