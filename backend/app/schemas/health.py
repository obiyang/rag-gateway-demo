from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class DependencyStatus(BaseModel):
    name: str
    status: Literal["ok", "down", "not_configured"]
    latency_ms: float | None = None
    details: str | None = None


class HealthResponse(BaseModel):
    service: str
    version: str
    environment: str
    status: Literal["ok", "degraded"]
    dependencies: list[DependencyStatus] = Field(default_factory=list)

