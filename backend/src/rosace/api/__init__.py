"""The HTTP interface, one module for each part of the app."""

from fastapi import APIRouter

from . import jobs, results, review, songs
from .services import Services

__all__ = ["Services", "router"]

router = APIRouter(prefix="/api")
for part in (songs, results, jobs, review):
    router.include_router(part.router)
