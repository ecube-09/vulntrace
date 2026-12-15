"""Versioned static observations, independent of test evidence."""
from alembic import op

revision = "0006_investigation"
down_revision = "0005_verification"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE scans (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            snapshot_id bigint NOT NULL REFERENCES snapshots, digest text NOT NULL,
            report jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE(snapshot_id,digest)
        );
        CREATE TRIGGER keep_scan BEFORE UPDATE OR DELETE ON scans
            FOR EACH ROW EXECUTE FUNCTION vt_keep_history();
    """)


def downgrade() -> None:
    op.execute("DROP TABLE scans")
