"""Publish the allowlisted verification snapshot, never raw engineering reports."""

import json
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from backend.app.security.dependencies import get_current_principal
from backend.app.security.principal import Principal

router = APIRouter(prefix="/showcase", tags=["verification showcase"])


@lru_cache(maxsize=1)
def snapshot():
    path = Path(__file__).resolve().parents[2] / "resources" / "quality_verification.json"
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/achievements")
def achievements():
    data = snapshot()
    return {
        "verified_on": data["verification_date"],
        "runs": [
            {"engine": row["engine"], "passed": row["passed"]}
            for row in data["runs"]
            if row["checkpoint"] == "Final verification"
        ],
        "source_records": data["data_quality"]["source_records"],
        "rules": data["data_quality"]["rules"],
    }


@router.get("/data-quality", dependencies=[Depends(get_current_principal)])
def data_quality():
    data = snapshot()
    return {"verified_on": data["verification_date"], **data["data_quality"]}


@router.get("/demo")
def demo_showcase(actor: Principal = Depends(get_current_principal)):
    if not actor.is_demo:
        raise HTTPException(404, "Demo showcase not found")
    data = snapshot()
    return {
        "verified_on": data["verification_date"],
        "runs": data["runs"],
        "checkout_example": data["checkout_example"],
    }
