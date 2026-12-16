"""Preserve root .env and add only missing, unique QualityShop local settings."""

import secrets
from pathlib import Path

path = Path(__file__).resolve().parents[1] / ".env"
lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
existing = {line.split("=", 1)[0].strip() for line in lines if "=" in line and not line.lstrip().startswith("#")}
defaults = {
    "QUALITYSHOP_POSTGRES_HOST": "127.0.0.1",
    "QUALITYSHOP_POSTGRES_PORT": "5434",
    "QUALITYSHOP_POSTGRES_DB": "qualityshop",
    "QUALITYSHOP_POSTGRES_USER": "qualityshop_user",
    "QUALITYSHOP_POSTGRES_PASSWORD": secrets.token_urlsafe(36),
    "QUALITYSHOP_ENV": "development",
    "QUALITYSHOP_SESSION_MINUTES": "240",
    "QUALITYSHOP_DEFECT_DEMO": "false",
}
missing = [f"{key}={value}" for key, value in defaults.items() if key not in existing]
if missing:
    path.write_text("\n".join(lines + ([""] if lines else []) + missing) + "\n", encoding="utf-8")
    print("Added missing QualityShop-only settings to the ignored project .env; existing values were preserved.")
else:
    print("QualityShop local settings already exist; no credentials were changed.")
