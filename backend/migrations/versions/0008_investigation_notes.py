"""Append-only comparison notes with retry identities."""

from alembic import op

revision = "0008_investigation_notes"
down_revision = "0007_reports"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE investigation_notes (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          impact_id bigint NOT NULL REFERENCES impact_reports,
          request_id uuid NOT NULL, actor text NOT NULL, body text NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(impact_id,request_id)
        );
        CREATE TRIGGER keep_notes BEFORE UPDATE OR DELETE ON investigation_notes
        FOR EACH ROW EXECUTE FUNCTION vt_keep_history()
    """)


def downgrade():
    op.execute("DROP TABLE investigation_notes")
