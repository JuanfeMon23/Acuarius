"""Persistencia del grupo familiar: confirmacion de la transaccion."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError

MSG_ACTION_FAILED = "No se pudo completar la acción. Inténtalo de nuevo."


async def commit_or_conflict(session: AsyncSession) -> None:
    """Confirma la transaccion; una carrera no prevista que viole un indice
    unico se revierte y se informa como 409 legible (nunca 500)."""
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ConflictError(MSG_ACTION_FAILED) from None
