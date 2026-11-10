"""Catalogos de Incubus para la seccion de resultados: exigen la misma sesion y
accion que el listado (`acuarius.results.view`). El frontend no habla con Incubus."""

from fastapi import APIRouter, Response

from app.core.incubus_catalogs import IncubusCatalogsDep, OrderStatusOut, ResultFlagOut
from app.core.permissions import CanViewResults

router = APIRouter(tags=["catalogos"])


@router.get("/order-statuses", response_model=list[OrderStatusOut])
async def list_order_statuses(
    catalogs: IncubusCatalogsDep, _user: CanViewResults, response: Response
) -> list[OrderStatusOut]:
    """Estados de orden (activos e inactivos: una orden antigua puede traer uno
    ya inactivo), por `sort_order`."""
    response.headers["Cache-Control"] = "private, max-age=60"
    return await catalogs.order_statuses.list_all()


@router.get("/result-flags", response_model=list[ResultFlagOut])
async def list_result_flags(
    catalogs: IncubusCatalogsDep, _user: CanViewResults, response: Response
) -> list[ResultFlagOut]:
    """Marcas de resultado (activas e inactivas), por `sort_order`."""
    response.headers["Cache-Control"] = "private, max-age=60"
    return await catalogs.result_flags.list_all()
