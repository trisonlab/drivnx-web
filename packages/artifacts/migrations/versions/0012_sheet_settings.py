"""A sheet's corrected range and header (DRIVN-67, ADR 0012).

Each is NULL until the user corrects it, and DrivnX finds the range or the header itself. Only a sheet has
them. A correction is saved on a new dataset for the sheet, as a CSV's is, so earlier runs still point at
what they read.
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite adds a column as NULL in every row, which passes these. `IS`, never `=`: a comparison with NULL is
    # NULL, and SQLite lets a NULL CHECK pass.
    op.execute(
        "ALTER TABLE dataset ADD COLUMN sheet_range TEXT"
        " CHECK (sheet_range IS NULL OR object_kind IS 'sheet')"
    )
    op.execute(
        "ALTER TABLE dataset ADD COLUMN sheet_has_header INTEGER"
        " CHECK (sheet_has_header IS NULL OR (object_kind IS 'sheet' AND sheet_has_header IN (0, 1)))"
    )


def downgrade() -> None:
    # A correction has nowhere to go at 0011, and dropping it would change what the user saved, so a workspace
    # with one is refused, as 0011 refuses one with sheets.
    if (
        op.get_bind()
        .exec_driver_sql(
            "SELECT 1 FROM dataset WHERE sheet_range IS NOT NULL OR sheet_has_header IS NOT NULL LIMIT 1"
        )
        .first()
    ):
        raise RuntimeError("This workspace has a sheet's corrected range or header, so it stays at 0012.")
    op.execute("ALTER TABLE dataset DROP COLUMN sheet_has_header")
    op.execute("ALTER TABLE dataset DROP COLUMN sheet_range")
