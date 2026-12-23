"""FastAPI application entry point."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import get_logger, setup_logging
from app.core.rate_limit import RateLimitMiddleware, SecurityHeadersMiddleware
from app.database.connection import init_db
from app.utils.storage import get_storage

setup_logging(level=settings.LOG_LEVEL, json_logs=settings.LOG_JSON)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_production_safety()
    get_storage()
    if settings.AUTO_CREATE_TABLES:
        init_db()
    logger.info("%s started (env=%s, task_backend=%s, llm=%s)", settings.APP_NAME, settings.ENVIRONMENT, settings.TASK_BACKEND, settings.LLM_PROVIDER)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Enterprise AI-Powered Document Intelligence Platform for OCR, structured invoice extraction, financial validation, cross-document verification, and semantic search.",
    docs_url="/docs" if settings.ENABLE_DOCS else None,
    redoc_url="/redoc" if settings.ENABLE_DOCS else None,
    openapi_url="/openapi.json" if settings.ENABLE_DOCS else None,
    lifespan=lifespan,
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)
app.add_middleware(
    RateLimitMiddleware,
    general_limit=settings.RATE_LIMIT_PER_MINUTE,
    auth_limit=settings.AUTH_RATE_LIMIT_PER_MINUTE,
    auth_prefix=f"{settings.API_V1_PREFIX}/auth",
    trust_proxy=settings.TRUST_PROXY_HEADERS,
)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError):
    payload = {"error": {"code": exc.code, "message": exc.message}}
    if exc.details is not None:
        payload["error"]["details"] = exc.details
    return JSONResponse(status_code=exc.status_code, content=payload)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError):
    errors = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "validation_error", "message": "Invalid request payload", "details": errors}},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "An unexpected server error occurred"}},
    )


@app.get("/health", tags=["System"])
def health():
    return {"status": "ok", "service": settings.APP_NAME, "environment": settings.ENVIRONMENT}


app.include_router(api_router, prefix=settings.API_V1_PREFIX)
