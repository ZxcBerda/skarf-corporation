"""Typed, non-secret application settings. API keys are loaded from environment/.env."""
from pathlib import Path
import os
from dataclasses import dataclass
from backend.database import DB_PATH, PROJECT_ROOT

@dataclass(frozen=True)
class Settings:
    app_name: str = "SKARFNET CORPORATION"
    database_path: str = str(DB_PATH)
    timeout_seconds: float = 12.0
    max_results: int = 8
    gdelt_api_key: str | None = None
    ripestat_use_authorized: bool = False
    urlscan_api_key: str | None = None
    abuseipdb_api_key: str | None = None
    virustotal_api_key: str | None = None
    virustotal_use_authorized: bool = False
    shodan_api_key: str | None = None
    censys_api_token: str | None = None
    censys_api_id: str | None = None
    censys_api_secret: str | None = None

def _dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values

def load_settings() -> Settings:
    from_file = _dotenv(PROJECT_ROOT / ".env")
    def get(name: str, default: str | None = None):
        return os.environ.get(name) or from_file.get(name) or default
    return Settings(
        database_path=get("SKARFNET_DB", str(DB_PATH)),
        timeout_seconds=float(get("SKARFNET_TIMEOUT", "12")),
        max_results=int(get("SKARFNET_MAX_RESULTS", "8")),
        gdelt_api_key=get("GDELT_API_KEY"),
        ripestat_use_authorized=get("RIPESTAT_USE_AUTHORIZED", "0").lower() in ("1", "true", "yes"),
        urlscan_api_key=get("URLSCAN_API_KEY"),
        abuseipdb_api_key=get("ABUSEIPDB_API_KEY"),
        virustotal_api_key=get("VIRUSTOTAL_API_KEY"),
        virustotal_use_authorized=get("VIRUSTOTAL_USE_AUTHORIZED", "0").lower() in ("1", "true", "yes"),
        shodan_api_key=get("SHODAN_API_KEY"),
        censys_api_token=get("CENSYS_API_TOKEN"),
        censys_api_id=get("CENSYS_API_ID"),
        censys_api_secret=get("CENSYS_API_SECRET"),
    )
