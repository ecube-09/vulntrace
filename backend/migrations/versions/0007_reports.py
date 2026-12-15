"""Archive provenance and immutable assessment reports."""
from alembic import op

revision = "0007_reports"
down_revision = "0006_investigation"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE archive_imports (
            snapshot_id bigint NOT NULL REFERENCES snapshots, archive_sha256 text NOT NULL,
            collection text NOT NULL, PRIMARY KEY(snapshot_id,archive_sha256)
        );
        CREATE TABLE assurance_reports (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            assessment_id bigint NOT NULL REFERENCES assessments, digest text NOT NULL,
            report jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE(assessment_id,digest)
        );
        CREATE TRIGGER keep_report BEFORE UPDATE OR DELETE ON assurance_reports
            FOR EACH ROW EXECUTE FUNCTION vt_keep_history();
        CREATE TRIGGER keep_archive BEFORE UPDATE OR DELETE ON archive_imports
            FOR EACH ROW EXECUTE FUNCTION vt_keep_history();
    """)


def downgrade() -> None:
    op.execute("DROP TABLE assurance_reports,archive_imports")
