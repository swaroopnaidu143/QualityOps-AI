"""Persist controlled engine outcomes, artifacts and data-quality results."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261216_0003"
down_revision: Union[str, None] = "175ff78bcce2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RUN_STATUSES = "'PENDING','QUEUED','RUNNING','PASSED','FAILED','CANCELLED','COMPLETED','SKIPPED','ERROR'"
RESULT_STATUSES = "'PASSED','FAILED','SKIPPED','BLOCKED','ERROR'"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_test_runs_test_run_status"), "test_runs", type_="check")
    op.create_check_constraint(op.f("ck_test_runs_test_run_status"), "test_runs", f"status IN ({RUN_STATUSES})")
    op.drop_constraint(op.f("ck_test_results_test_result_status"), "test_results", type_="check")
    op.create_check_constraint(op.f("ck_test_results_test_result_status"), "test_results", f"status IN ({RESULT_STATUSES})")
    op.add_column("test_runs", sa.Column("engine_type", sa.String(40), server_default="MANUAL", nullable=False))
    op.add_column("test_runs", sa.Column("execution_origin", sa.String(40), server_default="LOCAL_CLI", nullable=False))
    op.add_column("test_runs", sa.Column("duration_ms", sa.Integer(), nullable=True))
    op.create_check_constraint(op.f("ck_test_runs_duration_nonnegative"), "test_runs", "duration_ms IS NULL OR duration_ms >= 0")
    op.add_column("test_results", sa.Column("failure_category", sa.String(40), nullable=True))
    op.add_column("test_results", sa.Column("artifact_refs", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False))

    op.create_table("test_artifacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("test_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("test_result_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("kind", sa.String(24), nullable=False), sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False), sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("size_bytes >= 0", name="size_nonnegative"),
        sa.CheckConstraint("length(sha256) = 64", name="sha256_length"),
        sa.ForeignKeyConstraint(["test_result_id"], ["test_results.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["test_run_id"], ["test_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_test_artifacts"))
    op.create_index("ix_test_artifacts_test_run_id", "test_artifacts", ["test_run_id"])

    op.create_table("api_test_configurations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(120), nullable=False), sa.Column("base_url", sa.String(255), nullable=False),
        sa.Column("allowed_methods", postgresql.JSONB(astext_type=sa.Text()), server_default='["GET","POST","PUT","PATCH","DELETE"]', nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint("base_url IN ('http://127.0.0.1:8200', 'http://localhost:8200')", name="controlled_local_target"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_api_test_configurations"),
        sa.UniqueConstraint("project_id", "name", name="uq_api_test_config_project_name"))
    op.create_index("ix_api_test_configurations_project_id", "api_test_configurations", ["project_id"])

    op.create_table("data_quality_rules",
        sa.Column("rule_id", sa.String(80), nullable=False), sa.Column("name", sa.String(160), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False), sa.Column("description", sa.Text(), nullable=False),
        sa.CheckConstraint("severity IN ('INFO', 'WARN', 'ERROR', 'CRITICAL')", name="severity_values"),
        sa.PrimaryKeyConstraint("rule_id", name="pk_data_quality_rules"))
    op.create_table("data_quality_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False), sa.Column("rule_id", sa.String(80), nullable=False),
        sa.Column("test_run_id", postgresql.UUID(as_uuid=True), nullable=False), sa.Column("test_result_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False), sa.Column("records_checked", sa.Integer(), nullable=False),
        sa.Column("failed_records", sa.Integer(), nullable=False), sa.Column("passed_records", sa.Integer(), nullable=False),
        sa.Column("failure_percent", sa.Numeric(7, 3), nullable=False),
        sa.Column("sanitized_evidence", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("records_checked >= 0 AND failed_records >= 0 AND passed_records >= 0", name="counts_nonnegative"),
        sa.CheckConstraint("duration_ms >= 0", name="duration_nonnegative"),
        sa.CheckConstraint("failure_percent BETWEEN 0 AND 100", name="failure_percent_range"),
        sa.ForeignKeyConstraint(["rule_id"], ["data_quality_rules.rule_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["test_result_id"], ["test_results.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["test_run_id"], ["test_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_data_quality_results"))
    op.create_index("ix_data_quality_results_rule_id", "data_quality_results", ["rule_id"])
    op.create_index("ix_data_quality_results_test_run_id", "data_quality_results", ["test_run_id"])


def downgrade() -> None:
    op.drop_index("ix_data_quality_results_test_run_id", table_name="data_quality_results")
    op.drop_index("ix_data_quality_results_rule_id", table_name="data_quality_results")
    op.drop_table("data_quality_results")
    op.drop_table("data_quality_rules")
    op.drop_index("ix_api_test_configurations_project_id", table_name="api_test_configurations")
    op.drop_table("api_test_configurations")
    op.drop_index("ix_test_artifacts_test_run_id", table_name="test_artifacts")
    op.drop_table("test_artifacts")
    op.drop_column("test_results", "artifact_refs")
    op.drop_column("test_results", "failure_category")
    op.drop_constraint(op.f("ck_test_runs_duration_nonnegative"), "test_runs", type_="check")
    op.drop_column("test_runs", "duration_ms")
    op.drop_column("test_runs", "execution_origin")
    op.drop_column("test_runs", "engine_type")
    op.drop_constraint(op.f("ck_test_results_test_result_status"), "test_results", type_="check")
    op.create_check_constraint(op.f("ck_test_results_test_result_status"), "test_results", "status IN ('PASSED','FAILED','SKIPPED','BLOCKED')")
    op.drop_constraint(op.f("ck_test_runs_test_run_status"), "test_runs", type_="check")
    op.create_check_constraint(op.f("ck_test_runs_test_run_status"), "test_runs", "status IN ('QUEUED','RUNNING','PASSED','FAILED','CANCELLED','COMPLETED')")
