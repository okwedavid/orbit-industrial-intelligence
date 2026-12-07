"""ORBIT API application factory."""
from __future__ import annotations

import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging, log
from app.core.security import rate_limited
from app.db.session import engine

configure_logging()


def create_app() -> FastAPI:
    settings.validate_for_production()
    app = FastAPI(
        title="ORBIT — Industrial Intelligence Platform",
        description=(
            "Asset intelligence, computer-vision inspection, equipment health analytics, "
            "grounded maintenance knowledge and maintenance operations for manufacturers."
        ),
        version="1.0.0",
        docs_url="/api/docs" if settings.environment != "production" else "/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Organisation-Id", "X-Request-Id"],
    )

    @app.middleware("http")
    async def security_and_limits(request: Request, call_next):
        rid = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:16]
        request.state.request_id = rid
        key = f"{request.client.host if request.client else 'unknown'}:{request.url.path}"
        limit = settings.auth_rate_limit_per_minute if "/auth/" in request.url.path else settings.rate_limit_per_minute
        if request.method != "OPTIONS" and rate_limited(key.split(":")[0] + ":" + ("auth" if "/auth/" in request.url.path else "api"), limit):
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429, headers={"Retry-After": "30"})
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled_error", path=str(request.url.path), request_id=rid)
            return JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500)
        response.headers["X-Request-Id"] = rid
        response.headers["X-Response-Time-Ms"] = f"{(time.perf_counter() - started) * 1000:.1f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=(self)"
        if settings.environment == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.exception_handler(Exception)
    async def unhandled(_request: Request, exc: Exception):
        log.exception("unhandled_exception", error=str(exc))
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    @app.get("/api/health", tags=["system"], summary="Process health (liveness)")
    def health():
        return {"status": "ok", "service": "orbit-api", "version": "1.0.0", "environment": settings.environment}

    @app.get("/api/ready", tags=["system"], summary="Dependency readiness")
    def ready():
        checks: dict[str, str] = {}
        ok = True
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                checks["database"] = "ok"
                try:
                    conn.execute(text("SELECT '[1,2,3]'::vector"))
                    checks["pgvector"] = "ok"
                except Exception:
                    checks["pgvector"] = "unavailable"
        except Exception as exc:
            checks["database"] = f"error: {type(exc).__name__}"
            ok = False
        return JSONResponse({"status": "ready" if ok else "not_ready", "checks": checks}, status_code=200 if ok else 503)

    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.on_event("startup")
    def _startup() -> None:
        log.info("orbit_api_started", environment=settings.environment, demo_mode=settings.demo_mode)

    return app


app = create_app()
