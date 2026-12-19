"""Runtime configuration from environment variables (prefix ``EPM_``) or ``.env``."""

from functools import cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings.

    Attributes:
        entsoe_api_key: ENTSO-E Transparency Platform security token.
        reference_dir: Yearly reference tables (``plants.parquet``, ``production_units.parquet``).
        out_dir: Where the JSON files for the web app are written.
        overrides_path: Hand-kept plant locations that win over the JRC database.
        unit_lookback_days: Days searched back for an area's latest published unit output.
        max_requests_per_second: Client-side throttle (the API allows 400 requests/minute).
        max_concurrent_requests: Requests in flight at once (ENTSO-E answers take ~20 s).
        http_timeout: Per-request timeout in seconds.
    """

    model_config = SettingsConfigDict(env_prefix="EPM_", env_file=".env", extra="ignore")

    entsoe_api_key: SecretStr | None = None
    reference_dir: Path = Path("data/reference")
    out_dir: Path = Path("web/public/data")
    overrides_path: Path = Path("reference/plant_overrides.csv")
    unit_lookback_days: int = Field(default=8, ge=1)
    max_requests_per_second: float = 5.0
    max_concurrent_requests: int = Field(default=16, ge=1)
    http_timeout: float = 120.0

    entsoe_url: str = "https://web-api.tp.entsoe.eu/api"
    jrc_url: str = "https://zenodo.org/api/records/3574566/files/JRC-PPDB-OPEN.ver1.0.zip/content"


@cache
def get_settings() -> Settings:
    """Return the process-wide settings (cached)."""
    return Settings()
