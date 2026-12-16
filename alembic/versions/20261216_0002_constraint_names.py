"""Normalize constraint names to the metadata naming convention."""
from alembic import op

revision = "20261216_0002"
down_revision = "20261216_0001"
branch_labels = None
depends_on = None

RENAMES = (
    ("projects", "ck_projects_ck_projects_name_length", "ck_projects_name_length"),
    ("projects", "ck_projects_ck_projects_slug_length", "ck_projects_slug_length"),
    ("projects", "ck_projects_ck_projects_status_values", "ck_projects_status_values"),
    ("test_environments", "ck_test_environments_ck_test_environments_name_length",
     "ck_test_environments_name_length"),
    ("test_environments", "ck_test_environments_ck_test_environments_type_values",
     "ck_test_environments_type_values"),
)


def upgrade() -> None:
    for table, old_name, new_name in RENAMES:
        op.execute(f'ALTER TABLE "{table}" RENAME CONSTRAINT "{old_name}" TO "{new_name}"')


def downgrade() -> None:
    for table, old_name, new_name in reversed(RENAMES):
        op.execute(f'ALTER TABLE "{table}" RENAME CONSTRAINT "{new_name}" TO "{old_name}"')
