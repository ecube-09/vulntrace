"""Immutable snapshot index, version 1."""
from alembic import op

revision = "0001_index"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE repositories (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            path text UNIQUE NOT NULL
        );
        CREATE TABLE snapshots (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            repository_id bigint NOT NULL REFERENCES repositories,
            git_commit text NOT NULL, git_tree text NOT NULL, index_version text NOT NULL,
            indexed_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE(repository_id, git_commit, index_version)
        );
        CREATE TABLE source_blobs (
            sha256 char(64) PRIMARY KEY, content bytea NOT NULL
        );
        CREATE TABLE source_files (
            snapshot_id bigint NOT NULL REFERENCES snapshots,
            path text NOT NULL, sha256 char(64) REFERENCES source_blobs,
            diagnostics jsonb NOT NULL,
            PRIMARY KEY(snapshot_id, path)
        );
        CREATE TABLE entity_versions (
            snapshot_id bigint NOT NULL, path text NOT NULL,
            kind text NOT NULL, qualified_name text NOT NULL,
            line_start integer NOT NULL CHECK(line_start >= 1),
            line_end integer NOT NULL CHECK(line_end >= line_start),
            column_start integer NOT NULL CHECK(column_start >= 0), details jsonb NOT NULL,
            PRIMARY KEY(snapshot_id, path, kind, qualified_name, line_start, column_start),
            FOREIGN KEY(snapshot_id, path) REFERENCES source_files(snapshot_id, path)
        );
    """)


def downgrade() -> None:
    op.execute("DROP TABLE entity_versions, source_files, source_blobs, snapshots, repositories")
