from datetime import datetime, timezone
from typing import Optional
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(
    title="Fast Hello World API",
    description="High-performance, lightweight backend service.",
    version="1.0.0",
)

# Enable CORS for cross-origin client access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

START_TIME = datetime.now(timezone.utc)


class HelloResponse(BaseModel):
    message: str = Field(..., example="Hello, World!")
    timestamp: str = Field(..., example="2025-01-01T00:00:00Z")


class HealthResponse(BaseModel):
    status: str = Field(..., example="ok")
    uptime_seconds: float = Field(..., example=42.5)


@app.get("/", response_model=HelloResponse, tags=["Hello"])
async def root():
    """Default Hello World endpoint."""
    return HelloResponse(
        message="Hello, World!",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@app.get("/hello/{name}", response_model=HelloResponse, tags=["Hello"])
async def hello_name(name: str):
    """Personalized Hello endpoint."""
    return HelloResponse(
        message=f"Hello, {name}!",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """Service health and uptime monitor."""
    uptime = (datetime.now(timezone.utc) - START_TIME).total_seconds()
    return HealthResponse(
        status="ok",
        uptime_seconds=round(uptime, 2),
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
