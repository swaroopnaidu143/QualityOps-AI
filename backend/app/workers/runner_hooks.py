"""Classify assertions without serializing exception text or request payloads."""

import pytest


class AssertionClassifier:
    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self, item, call):
        outcome = yield
        report = outcome.get_result()
        if report.when == "call":
            item.rep_call = report
        if report.when == "call" and call.excinfo and call.excinfo.errisinstance(AssertionError):
            report.qualityops_category = "ASSERTION"
