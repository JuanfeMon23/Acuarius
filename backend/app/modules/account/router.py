"""Alta con codigo de activacion (publica) y cuenta de la sesion: rutas HTTP
(la logica vive en `controller.py`)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from leo_sdk import LeoUser

from app.core.http import client_ip
from app.core.leo import auth
from app.modules.account.controller import build_me, read_password_policy
from app.modules.account.deps import ActivationControllerDep, CurrentPatient
from app.modules.account.profile import router as profile_router
from app.modules.account.schemas import (
    ActivateInput,
    ActivateOutput,
    MeOutput,
    PasswordPolicyOutput,
)

router = APIRouter(tags=["cuenta"])
router.include_router(profile_router)


@router.post("/activate", status_code=201, response_model=ActivateOutput)
async def activate(
    body: ActivateInput, request: Request, controller: ActivationControllerDep
) -> ActivateOutput:
    return await controller.activate(body, client_ip(request, "unknown"))


@router.get("/me", response_model=MeOutput)
async def me(
    patient: CurrentPatient,
    user: Annotated[LeoUser, Depends(auth.current_person)],
) -> MeOutput:
    return build_me(patient, user)


@router.get("/password-policy", response_model=PasswordPolicyOutput)
async def password_policy(request: Request, response: Response) -> PasswordPolicyOutput:
    """PUBLICA: la politica vigente de Leo (activacion y perfil la muestran).
    Cacheable 30 s; limitada por IP."""
    policy = await read_password_policy(client_ip(request, "unknown"))
    response.headers["Cache-Control"] = "public, max-age=30"
    return policy
