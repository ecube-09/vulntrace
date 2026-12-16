"""Project historical scan observations without rewriting the original scans."""

from alembic import op

revision = "0011_backfill_candidates"
down_revision = "0010_candidate_findings"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            PERFORM vt_publish_scan_findings(id) FROM scans;
        END $$;
    """)


def downgrade() -> None:
    # Retain candidates and their reviews until the schema itself is removed.
    pass
