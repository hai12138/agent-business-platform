from typing import Literal, TypedDict

from fastapi import FastAPI


class HealthResponse(TypedDict):
    status: Literal["ok"]
    phase: Literal["S0"]


app = FastAPI(title="Agent业务产出平台", version="0.0.0")


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Return process health without exposing dependency or secret details."""
    return {"status": "ok", "phase": "S0"}
