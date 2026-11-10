"""Catalogo de tipos de documento: Leo es su dueno unico. Acuarius lo consume
por `GET /document-types` (credencial de servicio, audiencia `leo`) con cache
corta en memoria (`core/catalog_cache.py`) y nunca lo escribe ni lo copia a su BD."""

import time
from collections.abc import Callable
from functools import cache
from typing import Annotated

from fastapi import Depends

from app.core.catalog_cache import CACHE_TTL_SECONDS, CachedCatalog, CatalogItem
from app.core.exceptions import ValidationAppError
from app.core.service_client import ServiceClient, leo_service

__all__ = ["CACHE_TTL_SECONDS", "DocumentTypeOut", "DocumentTypes"]

PATH = "/document-types"


class DocumentTypeOut(CatalogItem):
    pass


class DocumentTypes(CachedCatalog[DocumentTypeOut]):
    def __init__(
        self, client: ServiceClient, clock: Callable[[], float] = time.monotonic
    ) -> None:
        super().__init__(client, PATH, DocumentTypeOut, "los tipos de documento", clock)

    async def require_active(self, code: str) -> str:
        """Devuelve el codigo normalizado (mayusculas) o 422 si no existe o esta
        inactivo en Leo."""
        normalized = code.strip().upper()
        if all(item.code != normalized for item in await self.list_active()):
            raise ValidationAppError(
                "El tipo de documento no existe o está inactivo.",
                [{"field": "document_type", "message": "tipo de documento no válido"}],
            )
        return normalized


@cache
def _shared() -> DocumentTypes:
    return DocumentTypes(leo_service())


def get_document_types() -> DocumentTypes:
    return _shared()


DocumentTypesDep = Annotated[DocumentTypes, Depends(get_document_types)]
