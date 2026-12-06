from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Response, status

from app.db.session import Database

logger = logging.getLogger(__name__)


def create_health_app(database: Database) -> FastAPI:
    app = FastAPI(
        title="Glassi Bot health API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.get("/health/live", tags=["health"])
    async def liveness() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    async def readiness(response: Response) -> dict[str, Any]:
        try:
            await database.ping()
        except Exception as exc:
            logger.warning("Database readiness check failed", exc_info=exc)
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "not_ready", "checks": {"database": "failed"}}
        return {"status": "ready", "checks": {"database": "ok"}}

    return app
