"""TrapProof 2.0 runtime configuration."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return float(raw)


@dataclass(frozen=True)
class Settings:
    host: str = field(default_factory=lambda: os.getenv("TRAPPROOF_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _env_int("TRAPPROOF_PORT", 8000))
    data_dir: Path = field(
        default_factory=lambda: BASE_DIR / os.getenv("TRAPPROOF_DATA_DIR", "data")
    )
    flows_dir: Path = field(default_factory=lambda: BASE_DIR / "flows")
    dashboard_dir: Path = field(default_factory=lambda: BASE_DIR / "apps" / "dashboard")
    traplab_dir: Path = field(default_factory=lambda: BASE_DIR / "apps" / "traplab")
    max_concurrent_runs: int = field(
        default_factory=lambda: max(1, min(4, _env_int("TRAPPROOF_MAX_CONCURRENT_RUNS", 2)))
    )
    run_timeout_seconds: int = field(
        default_factory=lambda: max(10, min(180, _env_int("TRAPPROOF_RUN_TIMEOUT_SECONDS", 60)))
    )
    timer_delay_seconds: float = field(
        default_factory=lambda: max(0.5, min(15.0, _env_float("TRAPPROOF_TIMER_DELAY_SECONDS", 3.0)))
    )
    timer_tolerance_ms: int = field(
        default_factory=lambda: max(300, min(10000, _env_int("TRAPPROOF_TIMER_TOLERANCE_MS", 1500)))
    )
    rule_version: str = "2.0.0"
    extra_allowed_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip()
            for o in os.getenv("TRAPPROOF_EXTRA_ALLOWED_ORIGINS", "").split(",")
            if o.strip()
        )
    )
    ai_provider: str = field(default_factory=lambda: os.getenv("TRAPPROOF_AI_PROVIDER", "none").strip().lower())
    ai_api_key: str = field(default_factory=lambda: os.getenv("TRAPPROOF_AI_API_KEY", "").strip())
    ai_model: str = field(default_factory=lambda: os.getenv("TRAPPROOF_AI_MODEL", "").strip())
    ai_base_url: str = field(default_factory=lambda: os.getenv("TRAPPROOF_AI_BASE_URL", "").strip())

    @property
    def db_path(self) -> Path:
        return self.data_dir / "trapproof.db"

    @property
    def artifacts_dir(self) -> Path:
        return self.data_dir / "artifacts"

    @property
    def allowed_local_origins(self) -> tuple[str, ...]:
        base = (
            f"http://127.0.0.1:{self.port}",
            f"http://localhost:{self.port}",
        )
        return base + self.extra_allowed_origins


settings = Settings()
