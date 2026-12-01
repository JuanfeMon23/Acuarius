"""Acceso a datos de resultados: solo la lectura del paciente consultado."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.account.models import Patient
from app.modules.family.access import can_view


async def find_patient(session: AsyncSession, patient_id: uuid.UUID) -> Patient | None:
    return await session.get(Patient, patient_id)


async def viewer_can_see(
    session: AsyncSession, viewer_id: uuid.UUID, owner_id: uuid.UUID
) -> bool:
    return await can_view(session, viewer_id, owner_id)
