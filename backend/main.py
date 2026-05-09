from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings

# Routers (stubs; real implementations can be added later)
from routers import (
    academic,
    auth,
    behavior,
    dashboard,
    enrollment,
    family,
    lookups,
    ml,
    simulation,
    students,
    tools,
)

app = FastAPI(title="DEWS API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.cors_origin],
    allow_credentials=True,
    allow_methods=["*"] ,
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


# API v1
app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(students.router, prefix=settings.api_prefix)
app.include_router(family.router, prefix=settings.api_prefix)
app.include_router(academic.router, prefix=settings.api_prefix)
app.include_router(behavior.router, prefix=settings.api_prefix)
app.include_router(enrollment.router, prefix=settings.api_prefix)
app.include_router(dashboard.router, prefix=settings.api_prefix)
app.include_router(lookups.router, prefix=settings.api_prefix)
app.include_router(tools.router, prefix=settings.api_prefix)
app.include_router(ml.router, prefix=settings.api_prefix)
app.include_router(simulation.router, prefix=settings.api_prefix)
