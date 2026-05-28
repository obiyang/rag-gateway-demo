from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from time import perf_counter

from fastapi import APIRouter, Request

from app.core.config import get_settings
from app.schemas.health import DependencyStatus, HealthResponse

router = APIRouter(prefix="/health", tags=["health"])

PingFn = Callable[[], Awaitable[bool | None]]


@router.get("/live", response_model=HealthResponse)
async def liveness() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        status="ok",
        dependencies=[],
    )


@router.get("/ready", response_model=HealthResponse)
async def readiness(request: Request) -> HealthResponse:
    settings = get_settings()
    checks = await asyncio.gather(
        _run_check("postgres", request.app.state.postgres.ping),
        _run_check("redis", request.app.state.redis.ping),
        _run_check("elasticsearch", request.app.state.elasticsearch.ping),
        _run_check("vertex_ai", request.app.state.vertex_ai.ping),
    )
    ready = all(check.status == "ok" for check in checks)

    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        status="ok" if ready else "degraded",
        dependencies=list(checks),
    )


async def _run_check(name: str, ping: PingFn) -> DependencyStatus:
    settings = get_settings()
    start = perf_counter()

    try:
        result = await asyncio.wait_for(ping(), timeout=settings.health_check_timeout_seconds)
        latency_ms = round((perf_counter() - start) * 1000, 2)

        if result is None:
            return DependencyStatus(
                name=name,
                status="not_configured",
                latency_ms=latency_ms,
                details="Dependency is not configured for this environment.",
            )

        return DependencyStatus(
            name=name,
            status="ok" if result else "down",
            latency_ms=latency_ms,
        )
    except Exception as exc:
        latency_ms = round((perf_counter() - start) * 1000, 2)
        return DependencyStatus(
            name=name,
            status="down",
            latency_ms=latency_ms,
            details=f"{exc.__class__.__name__}: {exc}",
        )

