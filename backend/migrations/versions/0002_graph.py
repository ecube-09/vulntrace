"""Pin reviewed dependencies to versioned requirements and source occurrences."""
from alembic import op

revision = "0002_graph"
down_revision = "0001_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE entity_versions ADD COLUMN component_id bigint GENERATED ALWAYS AS IDENTITY,
            ADD UNIQUE (snapshot_id, component_id);
        ALTER TABLE snapshots ADD UNIQUE (id, repository_id);
        CREATE TABLE invariants (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            repository_id bigint NOT NULL REFERENCES repositories,
            key text NOT NULL, category text NOT NULL CHECK (category IN
              ('authentication','role_based_authorization','resource_ownership','multi_tenant_isolation')),
            UNIQUE (repository_id, key), UNIQUE (id, repository_id)
        );
        CREATE TABLE invariant_versions (
            invariant_id bigint NOT NULL REFERENCES invariants,
            version integer NOT NULL CHECK (version >= 1),
            title text NOT NULL, description text NOT NULL, actor text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (invariant_id, version)
        );
        CREATE TABLE mappings (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            snapshot_id bigint NOT NULL, repository_id bigint NOT NULL,
            dependency_id bigint NOT NULL, dependent_id bigint,
            invariant_id bigint, version integer,
            proposed_by text NOT NULL, rationale text NOT NULL,
            proposed_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (snapshot_id, repository_id) REFERENCES snapshots(id, repository_id),
            FOREIGN KEY (snapshot_id, dependency_id) REFERENCES entity_versions(snapshot_id, component_id),
            FOREIGN KEY (snapshot_id, dependent_id) REFERENCES entity_versions(snapshot_id, component_id),
            FOREIGN KEY (invariant_id, repository_id) REFERENCES invariants(id, repository_id),
            FOREIGN KEY (invariant_id, version) REFERENCES invariant_versions MATCH FULL,
            CHECK ((dependent_id IS NULL) <> (invariant_id IS NULL)),
            CHECK (dependency_id <> dependent_id),
            UNIQUE NULLS NOT DISTINCT (snapshot_id, dependency_id, dependent_id, invariant_id, version)
        );
        CREATE TABLE mapping_reviews (
            mapping_id bigint NOT NULL REFERENCES mappings,
            sequence integer NOT NULL CHECK (sequence > 0),
            status text NOT NULL CHECK (status IN ('confirmed','rejected')),
            actor text NOT NULL, rationale text NOT NULL, reviewed_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (mapping_id, sequence)
        );
        CREATE VIEW reviewed_mappings AS
            SELECT m.*, COALESCE(r.status,'pending') AS status, COALESCE(r.sequence,0) AS sequence
            FROM mappings m LEFT JOIN LATERAL (
                SELECT status, sequence FROM mapping_reviews WHERE mapping_id=m.id
                ORDER BY sequence DESC LIMIT 1
            ) r ON true;
    """)


def downgrade() -> None:
    op.execute("""
        DROP VIEW reviewed_mappings;
        DROP TABLE mapping_reviews, mappings, invariant_versions, invariants;
        ALTER TABLE snapshots DROP CONSTRAINT snapshots_id_repository_id_key;
        ALTER TABLE entity_versions DROP COLUMN component_id;
    """)
