"""SQLAlchemy domain models loaded for Alembic metadata."""

from backend.app.models.api_test_configuration import ApiTestConfiguration
from backend.app.models.audit_log import AuditLog
from backend.app.models.auth_session import AuthRefreshTokenHistory, AuthSession, SessionType
from backend.app.models.data_quality import DataQualityResult, DataQualityRule
from backend.app.models.execution import Defect, DefectHistory, ExecutionJob, WorkerHeartbeat
from backend.app.models.insights import Insight, PerformanceMeasurement
from backend.app.models.project import Project, ProjectStatus
from backend.app.models.project_membership import ProjectMembership
from backend.app.models.test_artifact import TestArtifact
from backend.app.models.test_case import (
    AutomationType,
    TestCase,
    TestCaseStatus,
    TestCaseVersion,
    TestCategory,
    TestPriority,
)
from backend.app.models.test_environment import EnvironmentType, TestEnvironment
from backend.app.models.test_plan import PlanStatus, TestPlan, TestPlanSuite
from backend.app.models.test_run import ResultStatus, RunSource, RunStatus, TestResult, TestRun
from backend.app.models.test_suite import SuiteStatus, TestSuite, TestSuiteCase
from backend.app.models.user import User, UserRole

__all__ = [
    "AuditLog",
    "Defect",
    "DefectHistory",
    "ExecutionJob",
    "Insight",
    "PerformanceMeasurement",
    "WorkerHeartbeat",
    "ApiTestConfiguration",
    "AuthRefreshTokenHistory",
    "AuthSession",
    "AutomationType",
    "EnvironmentType",
    "DataQualityResult",
    "DataQualityRule",
    "PlanStatus",
    "Project",
    "ProjectMembership",
    "ProjectStatus",
    "ResultStatus",
    "RunSource",
    "RunStatus",
    "SessionType",
    "SuiteStatus",
    "TestCase",
    "TestArtifact",
    "TestCaseStatus",
    "TestCaseVersion",
    "TestCategory",
    "TestEnvironment",
    "TestPlan",
    "TestPlanSuite",
    "TestPriority",
    "TestResult",
    "TestRun",
    "TestSuite",
    "TestSuiteCase",
    "User",
    "UserRole",
]
