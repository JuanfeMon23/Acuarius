"""Autogestion del paciente: rutas HTTP de perfil y contrasena (la logica vive
en `profile_controller.py`)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from leo_sdk import LeoUser

from app.core.http import client_ip
from app.core.leo import auth
from app.modules.account.deps import CurrentPatient, ProfileControllerDep
from app.modules.account.profile_controller import read_profile
from app.modules.account.schemas import (
    PasswordChangeInput,
    ProfileOutput,
    ProfileUpdateInput,
)

router = APIRouter()

CurrentUser = Annotated[LeoUser, Depends(auth.current_person)]


@router.get("/profile", response_model=ProfileOutput)
async def get_profile(user: CurrentUser, _patient: CurrentPatient) -> ProfileOutput:
    return read_profile(user)


@router.patch("/profile", response_model=ProfileOutput)
async def update_profile(
    body: ProfileUpdateInput,
    request: Request,
    user: CurrentUser,
    patient: CurrentPatient,
    controller: ProfileControllerDep,
) -> ProfileOutput:
    return await controller.update_profile(body, user, patient, client_ip(request))


@router.post("/password", status_code=204)
async def change_password(
    body: PasswordChangeInput,
    request: Request,
    user: CurrentUser,
    patient: CurrentPatient,
    controller: ProfileControllerDep,
) -> Response:
    await controller.change_password(body, user, patient, client_ip(request))
    return Response(status_code=204)
