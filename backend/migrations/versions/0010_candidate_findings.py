"""Store normalized scan candidates and append-only human reviews."""

from alembic import op

revision = "0010_candidate_findings"
down_revision = "0009_web_runs"
branch_labels = depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE scans ADD CONSTRAINT scans_id_snapshot_key UNIQUE (id, snapshot_id);
        CREATE TABLE candidate_findings (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            scan_id bigint NOT NULL,
            snapshot_id bigint NOT NULL,
            ordinal integer NOT NULL CHECK (ordinal >= 1),
            analyzer text NOT NULL,
            analyzer_version text NOT NULL,
            rule_id text NOT NULL,
            kind text NOT NULL,
            message text NOT NULL,
            severity text,
            path text NOT NULL,
            source_sha256 char(64) NOT NULL REFERENCES source_blobs(sha256),
            line_start integer NOT NULL CHECK (line_start >= 1),
            column_start integer CHECK (column_start >= 1),
            line_end integer CHECK (line_end >= line_start),
            column_end integer CHECK (column_end IS NULL OR (column_end >= 1 AND line_end IS NOT NULL
                AND (line_end > line_start OR column_start IS NULL OR column_end >= column_start))),
            fingerprint char(64) NOT NULL,
            raw_format text NOT NULL,
            raw jsonb NOT NULL CHECK (jsonb_typeof(raw) = 'object'),
            created_at timestamptz NOT NULL,
            UNIQUE (scan_id, ordinal),
            FOREIGN KEY (scan_id, snapshot_id) REFERENCES scans(id, snapshot_id),
            FOREIGN KEY (snapshot_id, path) REFERENCES source_files(snapshot_id, path)
        );
        CREATE TABLE candidate_reviews (
            finding_id bigint NOT NULL REFERENCES candidate_findings,
            sequence integer NOT NULL CHECK (sequence >= 1),
            status text NOT NULL CHECK (status IN ('confirmed', 'rejected', 'unresolved')),
            actor text NOT NULL CHECK (char_length(actor) BETWEEN 1 AND 160),
            rationale text NOT NULL CHECK (char_length(rationale) BETWEEN 1 AND 4000),
            reviewed_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (finding_id, sequence)
        );
        CREATE TRIGGER keep_candidate BEFORE UPDATE OR DELETE ON candidate_findings
            FOR EACH ROW EXECUTE FUNCTION vt_keep_history();
        CREATE TRIGGER keep_candidate_review BEFORE UPDATE OR DELETE ON candidate_reviews
            FOR EACH ROW EXECUTE FUNCTION vt_keep_history();
        CREATE VIEW reviewed_candidate_findings AS
            SELECT f.*, COALESCE(r.status, 'pending') AS status, COALESCE(r.sequence, 0) AS sequence
            FROM candidate_findings f LEFT JOIN LATERAL (
                SELECT status, sequence FROM candidate_reviews WHERE finding_id=f.id
                ORDER BY sequence DESC LIMIT 1
            ) r ON true;
    """)
    # Both the historical backfill and live writes use the same projection.
    op.execute("""
        CREATE FUNCTION vt_publish_scan_findings(scan_key bigint, details jsonb DEFAULT '[]'::jsonb)
        RETURNS void LANGUAGE sql AS $$
            WITH observations AS (
                SELECT s.id, s.snapshot_id, s.created_at, o.ordinal, o.finding,
                       details -> (o.ordinal::integer - 1) AS detail,
                       CASE WHEN o.finding->>'kind' = 'advisory_version_match'
                            THEN 'vulntrace-advisory' ELSE s.report->>'scanner' END AS analyzer,
                       CASE WHEN o.finding->>'kind' = 'advisory_version_match'
                            THEN COALESCE(s.report->>'profile', s.report->>'version')
                            ELSE s.report->>'version' END AS analyzer_version
                FROM scans s CROSS JOIN LATERAL
                    jsonb_array_elements(s.report->'findings') WITH ORDINALITY AS o(finding, ordinal)
                WHERE s.id=scan_key
            )
            INSERT INTO candidate_findings(scan_id, snapshot_id, ordinal, analyzer, analyzer_version,
                rule_id, kind, message, severity, path, source_sha256, line_start, column_start,
                line_end, column_end, fingerprint, raw_format, raw, created_at)
            SELECT id, snapshot_id, ordinal, analyzer, analyzer_version, finding->>'rule',
                   COALESCE(finding->>'kind', CASE WHEN finding->>'rule' = 'invalid-syntax'
                            THEN 'syntax_diagnostic' ELSE 'static_analysis' END),
                   finding->>'message', detail->>'severity', finding->>'path',
                   (SELECT f.sha256 FROM source_files f WHERE f.snapshot_id=o.snapshot_id
                        AND f.path=o.finding->>'path' AND f.sha256=o.finding->>'sha256'),
                   (finding->>'line')::integer, (finding->>'column')::integer,
                   (detail->>'line_end')::integer, (detail->>'column_end')::integer,
                   encode(sha256(convert_to(jsonb_build_array(analyzer, finding->'rule', finding->'path',
                          finding->'sha256', finding->'line', finding->'column', finding->'message')::text,
                          'UTF8')), 'hex'),
                   COALESCE(detail->>'raw_format', 'scan-finding'), COALESCE(detail->'raw', finding), created_at
            FROM observations o ORDER BY ordinal ON CONFLICT (scan_id, ordinal) DO NOTHING
        $$;
    """)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION vt_publish_scan_findings(bigint, jsonb);
        DROP VIEW reviewed_candidate_findings;
        DROP TABLE candidate_reviews, candidate_findings;
        ALTER TABLE scans DROP CONSTRAINT scans_id_snapshot_key;
    """)
