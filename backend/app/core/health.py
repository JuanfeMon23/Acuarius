"""`GET /api/v1/health`: sonda de salud para el healthcheck del contenedor.

Transversal (no pertenece a ningun modulo de negocio), por eso vive en el
nucleo. Sin autenticacion; solo hace un `SELECT 1`, que no requiere permisos
de tabla (sirve con el rol `acuarius_app` de minimo privilegio).
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.core.exceptions import DatabaseUnavailableError

health_router = APIRouter(tags=["health"])


class HealthRead(BaseModel):
    status: Literal["ok"]
    database: Literal["ok"]


async def check_database(session: AsyncSession) -> HealthRead:
    """Ida y vuelta minima a la BD; 503 si no responde (sin cadenas de conexion)."""
    try:
        await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as error:
        raise DatabaseUnavailableError(
            "La base de datos no está disponible.",
            details={"reason": type(error).__name__},
        ) from error
    return HealthRead(status="ok", database="ok")


@health_router.get("/health", response_model=HealthRead)
async def get_health(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> HealthRead:
    return await check_database(session)
