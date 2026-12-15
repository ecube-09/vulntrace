"""Retain selection provenance and attempts even when no evidence could be published."""
from alembic import op

revision = "0005_verification"
down_revision = "0004_evidence"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE verification_runs (
            id uuid PRIMARY KEY, target_id bigint NOT NULL REFERENCES snapshots,
            impact_id bigint REFERENCES impact_reports,
            created_at timestamptz NOT NULL DEFAULT now(), report jsonb NOT NULL
        );
        CREATE INDEX verification_target ON verification_runs(target_id);
        CREATE TRIGGER keep_verification BEFORE UPDATE OR DELETE ON verification_runs
            FOR EACH ROW EXECUTE FUNCTION vt_keep_history();
    """)


def downgrade() -> None:
    op.execute("DROP TABLE verification_runs")
