"""Create Stage 1 project and controlled environment tables."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = "20261216_0001"
down_revision = None
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("length(name) BETWEEN 2 AND 120", name="ck_projects_name_length"),
        sa.CheckConstraint("length(slug) BETWEEN 2 AND 120", name="ck_projects_slug_length"),
        sa.CheckConstraint("status IN ('active', 'archived')", name="ck_projects_status_values"),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
        sa.UniqueConstraint("slug", name="uq_projects_slug"))
    op.create_index("ix_projects_status_created_at", "projects", ["status", "created_at"])
    op.create_table("test_environments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("environment_type", sa.String(length=11), nullable=False),
        sa.Column("base_url", sa.String(length=2048), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("length(name) BETWEEN 2 AND 100", name="ck_test_environments_name_length"),
        sa.CheckConstraint("environment_type IN ('local', 'development', 'staging')",
                           name="ck_test_environments_type_values"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_test_environments_project_id_projects",
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_test_environments"),
        sa.UniqueConstraint("project_id", "name", name="uq_test_environments_project_name"))
    op.create_index("ix_test_environments_project_id", "test_environments", ["project_id"])

def downgrade() -> None:
    op.drop_index("ix_test_environments_project_id", table_name="test_environments")
    op.drop_table("test_environments")
    op.drop_index("ix_projects_status_created_at", table_name="projects")
    op.drop_table("projects")
