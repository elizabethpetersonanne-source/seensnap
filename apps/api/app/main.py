from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from sqlalchemy.exc import TimeoutError as PoolTimeout
import logging
import time
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.router import api_router
from app.api.routes.share_pages import router as share_pages_router
from app.core.config import settings
from app.core.limiter import limiter


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings.validate_production_safety()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(PoolTimeout)
async def database_busy(request, exc):
    return JSONResponse(status_code=503, headers={"Retry-After": "2"},
                        content={"detail": "SeenSnap is busy. Please try again shortly."})


@app.middleware("http")
async def request_timing(request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = (time.perf_counter() - started) * 1000
    response.headers["Server-Timing"] = f"app;dur={elapsed:.1f}"
    if elapsed >= 1000 or response.status_code >= 500:
        # Route templates only: never log queries, tokens, account/title IDs.
        route = getattr(request.scope.get("route"), "path", "unmatched")
        logging.getLogger("seensnap.performance").warning(
            "api_timing route=%s method=%s status=%s duration_ms=%.1f",
            route, request.method, response.status_code, elapsed)
    return response

# CORS — needed for the Netlify QA web build (§21 of the Netlify brief).
# Native apps ignore CORS; when the allow-list is empty we still register the
# middleware so preflight OPTIONS get consistent handling without permissively
# broadcasting Access-Control-Allow-Origin.
_cors_origins = settings.parsed_cors_origins()
if _cors_origins or settings.cors_allowed_origin_regex:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_origin_regex=settings.cors_allowed_origin_regex or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["*"],
        max_age=600,
    )
app.include_router(api_router, prefix=settings.api_v1_prefix)
# Public share-page routes are mounted at the ROOT (no /api/v1 prefix) so
# shareable URLs read like https://seensnap.app/lists/{token} — clean URLs
# also matter for iOS Universal Links matching the paths listed in AASA.
app.include_router(share_pages_router)
uploads_dir = settings.uploads_path()
uploads_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")
app.mount("/media", StaticFiles(directory=str(uploads_dir)), name="media")


@app.get("/health", tags=["health"])
def healthcheck() -> dict[str, str]:
    import os
    return {"status": "ok", "environment": settings.environment,
            "commit": os.environ.get("SEENSNAP_RELEASE_COMMIT", "unknown"),
            "revision": os.environ.get("K_REVISION", "local")}
