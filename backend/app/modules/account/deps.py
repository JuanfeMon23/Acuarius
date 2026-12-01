"""Paciente de la sesion: UNICA fuente del documento que se consulta a Incubus."""

from typing import Annotated

from fastapi import Depends
from leo_sdk import LeoUser
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import AsyncSessionLocal, get_session
from app.core.document_types import DocumentTypesDep
from app.core.exceptions import ForbiddenError
from app.core.incubus import Incubus
from app.core.leo import auth
from app.modules.account import repository
from app.modules.account.controller import ActivationController
from app.modules.account.leo_users import LeoUsersDep
from app.modules.account.models import Patient
from app.modules.account.profile_controller import ProfileController

Session = Annotated[AsyncSession, Depends(get_session)]


async def _current_patient(
    session: Session, user: Annotated[LeoUser, Depends(auth.current_person)]
) -> Patient:
    patient = await repository.find_patient_by_leo_user(session, user.id)
    if patient is None:
        raise ForbiddenError("Tu cuenta no tiene un perfil de paciente.")
    return patient


CurrentPatient = Annotated[Patient, Depends(_current_patient)]


def get_recovery_sessions() -> async_sessionmaker[AsyncSession]:
    return AsyncSessionLocal


RecoverySessions = Annotated[
    async_sessionmaker[AsyncSession], Depends(get_recovery_sessions)
]


def get_activation_controller(
    session: Session,
    incubus: Incubus,
    leo_users: LeoUsersDep,
    recovery_sessions: RecoverySessions,
    document_types: DocumentTypesDep,
) -> ActivationController:
    return ActivationController(
        session, incubus, leo_users, recovery_sessions, document_types
    )


ActivationControllerDep = Annotated[
    ActivationController, Depends(get_activation_controller)
]


def get_profile_controller(session: Session) -> ProfileController:
    return ProfileController(session)


ProfileControllerDep = Annotated[ProfileController, Depends(get_profile_controller)]
