"""Append-only observations and target-relative assessment history."""
from alembic import op

revision = "0004_evidence"
down_revision = "0003_impact"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE evidence (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            repository_id bigint NOT NULL, snapshot_id bigint NOT NULL,
            invariant_id bigint NOT NULL, version integer NOT NULL, test_id bigint NOT NULL,
            run_id text NOT NULL, actor text NOT NULL, executed_at timestamptz NOT NULL,
            recorded_at timestamptz NOT NULL DEFAULT now(), environment_digest text NOT NULL,
            exit_code integer NOT NULL CHECK (exit_code BETWEEN 0 AND 255),
            outcome text NOT NULL CHECK (outcome IN ('passed','failed','inconclusive')),
            report_xml text NOT NULL, report_digest text NOT NULL, request_digest text NOT NULL,
            dependencies jsonb NOT NULL,
            FOREIGN KEY (snapshot_id,repository_id) REFERENCES snapshots(id,repository_id),
            FOREIGN KEY (snapshot_id,test_id) REFERENCES entity_versions(snapshot_id,component_id),
            FOREIGN KEY (invariant_id,repository_id) REFERENCES invariants(id,repository_id),
            FOREIGN KEY (invariant_id,version) REFERENCES invariant_versions,
            UNIQUE (repository_id,run_id,invariant_id,version,test_id)
        );
        CREATE INDEX evidence_snapshot_idx ON evidence(snapshot_id,invariant_id,version);
        CREATE TABLE assessments (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            base_id bigint NOT NULL REFERENCES snapshots, target_id bigint NOT NULL REFERENCES snapshots,
            digest text NOT NULL, report jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (base_id,target_id,digest)
        );
        CREATE FUNCTION vt_keep_history() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'Published assurance history is immutable'; END;
        $$;
        CREATE TRIGGER keep_evidence BEFORE UPDATE OR DELETE ON evidence
            FOR EACH ROW EXECUTE FUNCTION vt_keep_history();
        CREATE TRIGGER keep_assessment BEFORE UPDATE OR DELETE ON assessments
            FOR EACH ROW EXECUTE FUNCTION vt_keep_history();
        CREATE TRIGGER keep_impact BEFORE UPDATE OR DELETE ON impact_reports
            FOR EACH ROW EXECUTE FUNCTION vt_keep_history();
    """)


def downgrade() -> None:
    op.execute("""DROP TRIGGER keep_impact ON impact_reports;
                  DROP TABLE assessments,evidence; DROP FUNCTION vt_keep_history()""")
