"""Environment-driven settings (no secrets in code). See .env.example."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parents[1]


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes"}


@dataclass(frozen=True)
class Settings:
    environment: str
    sports_registry_path: Path
    model_registry_path: Path
    database_url: str | None          # Supabase pooled Postgres URL (runtime)
    service_key: str | None           # shared secret Express sends as X-Engine-Key
    supabase_jwt_secret: str | None   # verifies Supabase user tokens (HS256 projects)
    supabase_jwks_url: str | None     # or verify via JWKS (asymmetric-key projects)
    allow_demo_predictions: bool
    max_batch_size: int

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


def load_settings() -> Settings:
    root = ENGINE_ROOT
    return Settings(
        environment=os.getenv("ENVIRONMENT", "development"),
        sports_registry_path=Path(os.getenv("SPORTS_REGISTRY_PATH", root.parent / "shared" / "sports.json")),
        model_registry_path=Path(os.getenv("MODEL_REGISTRY_PATH", root / "var" / "model_registry.json")),
        database_url=os.getenv("DATABASE_URL") or None,
        service_key=os.getenv("ENGINE_SERVICE_KEY") or None,
        supabase_jwt_secret=os.getenv("SUPABASE_JWT_SECRET") or None,
        supabase_jwks_url=os.getenv("SUPABASE_JWKS_URL") or None,
        allow_demo_predictions=_bool("ALLOW_DEMO_PREDICTIONS", True),
        max_batch_size=int(os.getenv("MAX_BATCH_SIZE", "50")),
    )
