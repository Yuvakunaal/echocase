"""Orders, parcels, carrier events, refunds, policies and original decisions.

Money is whole paise. Times are stored with time zone. Every key includes merchant_id.
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE merchants (
    merchant_id text PRIMARY KEY,
    name text NOT NULL,
    business_time_zone text NOT NULL
);
CREATE TABLE orders (
    merchant_id text NOT NULL REFERENCES merchants,
    order_id text NOT NULL,
    customer_ref text NOT NULL,
    region text NOT NULL,
    currency text NOT NULL CHECK (currency = 'INR'),
    status text NOT NULL,
    paid_paise bigint NOT NULL CHECK (paid_paise >= 0),
    placed_at timestamptz NOT NULL,
    PRIMARY KEY (merchant_id, order_id)
);
CREATE TABLE order_items (
    merchant_id text NOT NULL,
    order_id text NOT NULL,
    line_id text NOT NULL,
    product text NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    allocated_paid_paise bigint NOT NULL CHECK (allocated_paid_paise >= 0),
    PRIMARY KEY (merchant_id, order_id, line_id),
    FOREIGN KEY (merchant_id, order_id) REFERENCES orders
);
CREATE TABLE shipments (
    merchant_id text NOT NULL,
    parcel_id text NOT NULL,
    order_id text NOT NULL,
    PRIMARY KEY (merchant_id, parcel_id),
    UNIQUE (merchant_id, order_id, parcel_id),
    FOREIGN KEY (merchant_id, order_id) REFERENCES orders
);
CREATE TABLE shipment_allocations (
    merchant_id text NOT NULL,
    order_id text NOT NULL,
    parcel_id text NOT NULL,
    line_id text NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (merchant_id, parcel_id, line_id),
    FOREIGN KEY (merchant_id, order_id, parcel_id)
        REFERENCES shipments (merchant_id, order_id, parcel_id),
    FOREIGN KEY (merchant_id, order_id, line_id) REFERENCES order_items
);
CREATE TABLE carrier_events (
    merchant_id text NOT NULL,
    source_event_id text NOT NULL,
    parcel_id text NOT NULL,
    status text NOT NULL CHECK (status IN ('in_transit', 'delivered', 'lost')),
    occurred_at timestamptz NOT NULL,
    received_at timestamptz NOT NULL,
    PRIMARY KEY (merchant_id, source_event_id),
    FOREIGN KEY (merchant_id, parcel_id) REFERENCES shipments
);
CREATE TABLE refunds (
    merchant_id text NOT NULL,
    idempotency_key text NOT NULL,
    order_id text NOT NULL,
    line_id text NOT NULL,
    units integer NOT NULL CHECK (units > 0),
    status text NOT NULL CHECK (status IN ('pending', 'settled', 'failed')),
    amount_paise bigint NOT NULL CHECK (amount_paise > 0),
    provider_reference text NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (merchant_id, idempotency_key),
    FOREIGN KEY (merchant_id, order_id, line_id) REFERENCES order_items
);
CREATE TABLE replacements (
    merchant_id text NOT NULL,
    idempotency_key text NOT NULL,
    order_id text NOT NULL,
    line_id text NOT NULL,
    units integer NOT NULL CHECK (units > 0),
    status text NOT NULL CHECK (status IN ('open', 'closed', 'cancelled')),
    provider_reference text NOT NULL,
    recorded_at timestamptz NOT NULL,
    PRIMARY KEY (merchant_id, idempotency_key),
    FOREIGN KEY (merchant_id, order_id, line_id) REFERENCES order_items
);
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE TABLE policies (
    merchant_id text NOT NULL REFERENCES merchants,
    policy_id text NOT NULL,
    version integer NOT NULL,
    region text NOT NULL,
    effective_from timestamptz NOT NULL,
    effective_until timestamptz,
    rules jsonb NOT NULL,
    PRIMARY KEY (merchant_id, policy_id, version),
    CHECK (effective_until IS NULL OR effective_until > effective_from),
    EXCLUDE USING gist (
        merchant_id WITH =, region WITH =,
        tstzrange(effective_from, effective_until) WITH &&
    )
);
CREATE TABLE decisions (
    merchant_id text NOT NULL,
    decision_id text NOT NULL,
    order_id text NOT NULL,
    line_id text NOT NULL,
    decided_at timestamptz NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('denied', 'approved')),
    reason_code text NOT NULL,
    policy_id text NOT NULL,
    policy_version integer NOT NULL,
    evidence_snapshot jsonb NOT NULL,
    PRIMARY KEY (merchant_id, decision_id),
    FOREIGN KEY (merchant_id, order_id, line_id) REFERENCES order_items,
    FOREIGN KEY (merchant_id, policy_id, policy_version) REFERENCES policies
);
CREATE INDEX decisions_by_reason ON decisions (merchant_id, reason_code, decided_at);

-- The original decision is never rewritten.
CREATE FUNCTION forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% rows cannot be changed or deleted', TG_TABLE_NAME;
END $$;
CREATE TRIGGER decisions_are_permanent BEFORE UPDATE OR DELETE ON decisions
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(TABLES.replace("%", "%%"))


def downgrade() -> None:
    op.execute(
        "DROP TABLE decisions, policies, replacements, refunds, carrier_events, "
        "shipment_allocations, shipments, order_items, orders, merchants"
    )
    op.execute("DROP FUNCTION forbid_change()")
