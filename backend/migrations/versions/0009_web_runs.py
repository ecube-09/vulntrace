from alembic import op

revision = "0009_web_runs"
down_revision = "0008_investigation_notes"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE web_run_requests(
        id uuid PRIMARY KEY, target_id bigint NOT NULL REFERENCES snapshots,
        impact_id bigint REFERENCES impact_reports, created_at timestamptz NOT NULL DEFAULT now())""")


def downgrade():
    op.execute("DROP TABLE web_run_requests")
