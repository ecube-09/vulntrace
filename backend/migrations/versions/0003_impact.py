"""Persist immutable comparison reports with pinned review witnesses."""
from alembic import op

revision = "0003_impact"
down_revision = "0002_graph"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE impact_reports (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            base_id bigint NOT NULL REFERENCES snapshots, target_id bigint NOT NULL REFERENCES snapshots,
            digest text NOT NULL, report jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (base_id,target_id,digest)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE impact_reports")
