"""Acceso a datos de account: pacientes y casos de recuperacion de alta."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.account.models import ActivationRecovery, Patient


async def patient_exists(
    session: AsyncSession, document_type: str, document_number: str
) -> bool:
    row = (
        await session.execute(
            select(Patient.id).where(
                Patient.document_type == document_type,
                Patient.document_number == document_number,
            )
        )
    ).first()
    return row is not None


async def find_patient_by_leo_user(
    session: AsyncSession, leo_user_id: uuid.UUID
) -> Patient | None:
    return (
        await session.execute(select(Patient).where(Patient.leo_user_id == leo_user_id))
    ).scalar_one_or_none()


async def add_patient(session: AsyncSession, patient: Patient) -> None:
    """Persiste el paciente; puede lanzar `IntegrityError` (quien llama decide)."""
    session.add(patient)
    await session.commit()


async def rollback(session: AsyncSession) -> None:
    await session.rollback()


async def save_recovery(
    sessions: async_sessionmaker[AsyncSession], recovery: ActivationRecovery
) -> None:
    """Sesion y commit propios: la del request pudo hacer rollback."""
    async with sessions() as own:
        own.add(recovery)
        await own.commit()


async def update_display_name(
    session: AsyncSession, patient: Patient, display_name: str
) -> None:
    patient.display_name = display_name
    await session.commit()
