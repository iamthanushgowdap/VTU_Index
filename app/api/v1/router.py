"""API v1 router aggregation."""

from fastapi import APIRouter
from app.api.v1 import admin, extras, health, resources, search, sources, statistics, taxonomy

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(search.router, tags=["Search"])
api_router.include_router(extras.router, tags=["Intelligence & Observability"])
api_router.include_router(resources.router, tags=["Resources"])
api_router.include_router(taxonomy.router, tags=["Taxonomy"])
api_router.include_router(sources.router, tags=["Sources"])
api_router.include_router(statistics.router, tags=["Statistics"])
api_router.include_router(admin.router, prefix="/admin", tags=["Admin"])
