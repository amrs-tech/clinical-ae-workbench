from __future__ import annotations

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    routes_adverse_events,
    routes_brief,
    routes_evidence,
    routes_health,
    routes_labels,
    routes_normalize,
    routes_pubmed,
    routes_reports,
    routes_signal,
)
from app.clients.openfda_client import OpenFdaError
from app.config import settings


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="No-PHI public drug adverse event intelligence API.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_health.router)
app.include_router(routes_normalize.router)
app.include_router(routes_adverse_events.router)
app.include_router(routes_labels.router)
app.include_router(routes_pubmed.router)
app.include_router(routes_signal.router)
app.include_router(routes_brief.router)
app.include_router(routes_evidence.router)
app.include_router(routes_reports.router)


@app.exception_handler(OpenFdaError)
async def openfda_error_handler(_, exc: OpenFdaError):
    return JSONResponse(
        status_code=502,
        content={
            "error": "The openFDA public data service could not be reached or returned an error. Please retry later.",
            "detail": str(exc),
        },
    )


@app.exception_handler(httpx.HTTPError)
async def public_data_http_error_handler(_, exc: httpx.HTTPError):
    return JSONResponse(
        status_code=502,
        content={
            "error": "A public data source could not be reached or returned an error. Please retry later.",
            "detail": str(exc),
        },
    )
