"""Test-only, isolated demonstration; intentionally failing behavior is not main regression."""

from automation.defect.demo import run_demo


def test_coupon_defect_is_detected_and_corrected_case_passes():
    report = run_demo()
    assert report["expected_total"] == "800.00"
    assert report["intentional_defect"] == {
        "observed_total": "900.00",
        "detected": True,
        "classification": "FAILURE_DETECTED",
    }
    assert report["corrected_implementation"]["observed_total"] == "800.00"
    assert report["corrected_implementation"]["passed"] is True
