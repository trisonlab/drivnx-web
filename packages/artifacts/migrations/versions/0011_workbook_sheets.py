"""A workbook's sheets, in workbook order, marked hidden or not, and which are chosen (DRIVN-66).

Each sheet listed is a dataset named after it, as a database's objects are (DRIVN-45), so a
chosen sheet is profiled as a chosen object is. Only the sheet's name is saved, never a cell.
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

KEPT = (
    "id, source_id, name, replaced_at, schema_name, object_name, object_kind, estimated_rows,"
    " readable, populated, chosen"
)
DATABASE_OBJECT_KINDS = "'table', 'partitioned_table', 'view', 'materialized_view'"


def _rebuild(columns: str) -> None:
    # SQLite can't change a CHECK in place, so the table is rebuilt as 0010 rebuilt `source`. The
    # upgrade runs with foreign keys off (`artifacts.schema`); `field`, `observation`,
    # `dictionary_entry`, `contract` and `declared_key` refer to `dataset` by name.
    op.execute(f"CREATE TABLE dataset_new ({columns})")
    op.execute(f"INSERT INTO dataset_new ({KEPT}) SELECT {KEPT} FROM dataset ORDER BY rowid")
    op.execute("DROP TABLE dataset")
    op.execute("ALTER TABLE dataset_new RENAME TO dataset")


def _indexes() -> None:
    op.execute(
        "CREATE UNIQUE INDEX one_current_dataset ON dataset (source_id) "
        "WHERE replaced_at IS NULL AND object_name IS NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX one_current_object ON dataset (source_id, schema_name, object_name) "
        "WHERE replaced_at IS NULL AND object_name IS NOT NULL"
    )


def upgrade() -> None:
    # A sheet has a name and no schema; a database's object has both; a file's one dataset has
    # neither. Only a database's object has read access and an estimate.
    # `IS`, never `=`: a comparison with NULL is NULL, and SQLite lets a NULL CHECK pass.
    not_database_object = "(object_kind IS NULL OR object_kind IS 'sheet')"
    _rebuild(
        f"""
        id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL REFERENCES source (id),
        name TEXT NOT NULL,
        replaced_at TEXT,
        schema_name TEXT,
        object_name TEXT,
        object_kind TEXT CHECK (
            object_kind IS NULL OR object_kind IN ({DATABASE_OBJECT_KINDS}, 'sheet')
        ),
        estimated_rows INTEGER CHECK (estimated_rows >= 0),
        readable INTEGER CHECK (readable IS NULL OR readable IN (0, 1)),
        populated INTEGER CHECK (populated IS NULL OR populated IN (0, 1)),
        chosen INTEGER NOT NULL DEFAULT 0 CHECK (chosen IN (0, 1)),
        sheet_position INTEGER CHECK (sheet_position >= 0),
        hidden INTEGER CHECK (hidden IN (0, 1)),
        CHECK ((object_kind IS NULL) = (object_name IS NULL)),
        CHECK ((schema_name IS NULL) = {not_database_object}),
        CHECK ((readable IS NULL) = {not_database_object}),
        CHECK ((populated IS NULL) = {not_database_object}),
        CHECK ((object_kind IS 'sheet') = (sheet_position IS NOT NULL)),
        CHECK ((object_kind IS 'sheet') = (hidden IS NOT NULL)),
        -- A database's object can be chosen only if the user can read it (DRIVN-45 AC-10);
        -- any sheet can, and a file's one dataset is never chosen.
        CHECK (
            chosen = 0 OR object_kind IS 'sheet' OR (readable IS 1 AND populated IS 1)
        )
        """
    )
    _indexes()
    # A sheet's schema is NULL, which a unique index counts as different every time, so
    # `one_current_object` can't stop a second current dataset for the same sheet.
    op.execute(
        "CREATE UNIQUE INDEX one_current_sheet ON dataset (source_id, object_name) "
        "WHERE replaced_at IS NULL AND object_kind = 'sheet'"
    )


def downgrade() -> None:
    # A sheet has nowhere to go in the old table, and runs may refer to it, so a workspace with
    # one is refused, not emptied, as 0010 refuses an XLSX source.
    if (
        op.get_bind()
        .exec_driver_sql("SELECT 1 FROM dataset WHERE object_kind = 'sheet' LIMIT 1")
        .first()
    ):
        raise RuntimeError("This workspace has a workbook's sheets, so it stays at 0011.")
    # The table as 0004 built it, with the columns 0005 and 0008 added.
    _rebuild(
        f"""
        id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL REFERENCES source (id),
        name TEXT NOT NULL,
        replaced_at TEXT,
        schema_name TEXT,
        object_name TEXT,
        object_kind TEXT CHECK (
            (object_kind IS NULL OR object_kind IN ({DATABASE_OBJECT_KINDS}))
            AND (object_kind IS NULL) = (schema_name IS NULL)
            AND (object_kind IS NULL) = (object_name IS NULL)
        ),
        estimated_rows INTEGER CHECK (estimated_rows >= 0),
        readable INTEGER CHECK (
            (readable IS NULL OR readable IN (0, 1))
            AND (readable IS NULL) = (object_kind IS NULL)
        ),
        populated INTEGER CHECK (
            (populated IS NULL OR populated IN (0, 1))
            AND (populated IS NULL) = (object_kind IS NULL)
        ),
        chosen INTEGER NOT NULL DEFAULT 0
            CHECK (chosen = 0 OR (chosen = 1 AND readable IS 1 AND populated IS 1))
        """
    )
    _indexes()
