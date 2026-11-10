"""Catalogos de Incubus (dueno unico) que Acuarius consume por
`GET /api/v1/catalogs/{slug}` con la credencial de servicio de `core/incubus.py`:
estados de orden (`queue-statuses`) y marcas de resultado (`result-flags`).
Cache corta con copia vencida (`core/catalog_cache.py`); nada se guarda en BD."""

from dataclasses import dataclass
from functools import cache
from typing import Annotated, Literal

from fastapi import Depends

from app.core.catalog_cache import CachedCatalog, CatalogItem
from app.core.service_client import ServiceClient, incubus_service

CATALOGS_PATH = "/api/v1/catalogs"


class OrderStatusOut(CatalogItem):
    is_terminal: bool


class ResultFlagOut(CatalogItem):
    variant: Literal["success", "warning", "danger"]
    show_in_report: bool


@dataclass(frozen=True)
class IncubusCatalogs:
    order_statuses: CachedCatalog[OrderStatusOut]
    result_flags: CachedCatalog[ResultFlagOut]

    @classmethod
    def from_client(cls, client: ServiceClient) -> "IncubusCatalogs":
        return cls(
            CachedCatalog(
                client,
                f"{CATALOGS_PATH}/queue-statuses",
                OrderStatusOut,
                "los estados de la orden",
            ),
            CachedCatalog(
                client,
                f"{CATALOGS_PATH}/result-flags",
                ResultFlagOut,
                "las marcas de resultado",
            ),
        )


@cache
def _shared() -> IncubusCatalogs:
    return IncubusCatalogs.from_client(incubus_service())


def get_incubus_catalogs() -> IncubusCatalogs:
    return _shared()


IncubusCatalogsDep = Annotated[IncubusCatalogs, Depends(get_incubus_catalogs)]
