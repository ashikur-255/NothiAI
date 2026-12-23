"""API v1 router aggregating all feature routers."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import analytics, auth, documents, invoices, jobs, search, validation, verification

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(documents.router)
api_router.include_router(invoices.router)
api_router.include_router(validation.router)
api_router.include_router(verification.router)
api_router.include_router(search.router)
api_router.include_router(jobs.router)
api_router.include_router(analytics.router)
