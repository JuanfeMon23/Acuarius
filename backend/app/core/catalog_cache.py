"""Cache corta en memoria de un catalogo ajeno (se consume por API, nunca se
copia a la BD). Si el dueno no responde se sirve la ultima copia conocida
(aunque vencida); sin copia, `UpstreamError`."""

import logging
import time
from collections.abc import Callable

from pydantic import BaseModel, TypeAdapter, ValidationError

from app.core.exceptions import UpstreamError
from app.core.service_client import ServiceClient

logger = logging.getLogger("app.catalog_cache")

CACHE_TTL_SECONDS = 60.0


class CatalogItem(BaseModel):
    code: str
    name: str
    sort_order: int
    is_active: bool


class CachedCatalog[Item: CatalogItem]:
    """Catalogo completo (activos e inactivos) ordenado por `sort_order`."""

    def __init__(
        self,
        client: ServiceClient,
        path: str,
        item_type: type[Item],
        label: str,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._path = path
        self._adapter = TypeAdapter(list[item_type])
        self._label = label
        self._clock = clock
        self._items: list[Item] | None = None
        self._expires_at = 0.0

    def _unavailable(self) -> UpstreamError:
        return UpstreamError(f"No se pudo consultar {self._label}. Inténtalo de nuevo.")

    async def _fetch(self) -> list[Item]:
        response = await self._client.request("GET", self._path)
        if response.status_code != 200:
            raise self._unavailable()
        try:
            return self._adapter.validate_python(response.json())
        except (ValueError, ValidationError):
            raise self._unavailable() from None

    async def list_all(self) -> list[Item]:
        if self._items is not None and self._clock() < self._expires_at:
            return self._items
        try:
            fetched = await self._fetch()
        except UpstreamError:
            if self._items is None:
                raise
            logger.warning("El dueño no entregó %s; se usa la copia.", self._label)
            return self._items
        self._items = sorted(fetched, key=lambda item: item.sort_order)
        self._expires_at = self._clock() + CACHE_TTL_SECONDS
        return self._items

    async def list_active(self) -> list[Item]:
        return [item for item in await self.list_all() if item.is_active]
