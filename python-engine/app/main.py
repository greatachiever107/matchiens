"""Matchiens prediction engine (FastAPI). Run: uvicorn app.main:app --host 0.0.0.0 --port 8000"""
from __future__ import annotations

import json
import logging
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import health, models, predictions
from .config import Settings, load_settings
from .core.prediction_service import PredictionService
from .core.registry import SportRegistry
from .training.model_registry import ModelRegistry

log = logging.getLogger("matchiens.engine")


class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({"level": record.levelname, "msg": record.getMessage(), **getattr(record, "extra_fields", {})})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    h = logging.StreamHandler()
    h.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[h], force=True)

    app = FastAPI(title="Matchiens Engine", version="0.1.0",
                  docs_url=None if settings.is_production else "/docs", redoc_url=None, openapi_url=None if settings.is_production else "/openapi.json")
    app.state.settings = settings
    app.state.sports = SportRegistry.from_file(settings.sports_registry_path)
    app.state.models = ModelRegistry(settings.model_registry_path)
    app.state.predictions = PredictionService(app.state.sports, settings)

    @app.middleware("http")
    async def access_log(request: Request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        log.info("request", extra={"extra_fields": {"method": request.method, "path": request.url.path,
                                                    "status": response.status_code, "ms": round((time.perf_counter() - t0) * 1000, 1)}})
        return response

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("unhandled error")
        return JSONResponse({"error": "Internal engine error."}, status_code=500)  # no internals leaked

    for r in (health.router, models.router, predictions.router):
        app.include_router(r)
    return app


app = create_app()
