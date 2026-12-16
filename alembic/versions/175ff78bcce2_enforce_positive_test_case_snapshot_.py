"""enforce positive test case snapshot versions"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '175ff78bcce2'
down_revision: Union[str, None] = 'a1a82971529d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_check_constraint(
        op.f("ck_test_case_versions_version_positive"),
        "test_case_versions",
        "version >= 1",
    )
    op.create_check_constraint(
        op.f("ck_test_results_case_version_positive"),
        "test_results",
        "test_case_version >= 1",
    )

def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_test_results_case_version_positive"), "test_results", type_="check"
    )
    op.drop_constraint(
        op.f("ck_test_case_versions_version_positive"), "test_case_versions", type_="check"
    )
