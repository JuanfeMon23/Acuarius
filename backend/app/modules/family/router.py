"""Grupo familiar: rutas HTTP (la logica vive en `controller.py`).

AUTORIZACION POR OBJETO: todo se resuelve contra el paciente de la sesion; un id
ajeno responde 404 neutro. Cada accion se audita sin datos de salud (solo ids).
"""

import uuid

from fastapi import APIRouter, Request, Response

from app.core.http import client_ip
from app.core.permissions import (
    CanInviteFamily,
    CanManageFamily,
    CanRespondFamily,
    CanViewFamily,
)
from app.modules.account.deps import CurrentPatient
from app.modules.family.dependencies import FamilyControllerDep
from app.modules.family.schemas import (
    FamilyMeOut,
    InviteInput,
    InviteOutput,
    StatusOut,
)

router = APIRouter(tags=["familia"])


def _ip(request: Request) -> str:
    return client_ip(request, "unknown")


@router.get("/me", response_model=FamilyMeOut)
async def family_me(
    controller: FamilyControllerDep,
    current_patient: CurrentPatient,
    _can_view: CanViewFamily,
) -> FamilyMeOut:
    return await controller.overview(current_patient)


@router.post("/invitations", status_code=202, response_model=InviteOutput)
async def invite(
    body: InviteInput,
    request: Request,
    controller: FamilyControllerDep,
    current_patient: CurrentPatient,
    user: CanInviteFamily,
) -> InviteOutput:
    await controller.invite(
        current_patient, user, body.document_type, body.document_number, _ip(request)
    )
    return InviteOutput()


@router.post("/invitations/{invitation_id}/accept", response_model=StatusOut)
async def accept_invitation(
    invitation_id: uuid.UUID,
    request: Request,
    controller: FamilyControllerDep,
    current_patient: CurrentPatient,
    user: CanRespondFamily,
) -> StatusOut:
    message = await controller.accept_invitation(
        current_patient, user, invitation_id, _ip(request)
    )
    return StatusOut(message=message)


@router.post("/invitations/{invitation_id}/reject", response_model=StatusOut)
async def reject_invitation(
    invitation_id: uuid.UUID,
    request: Request,
    controller: FamilyControllerDep,
    current_patient: CurrentPatient,
    user: CanRespondFamily,
) -> StatusOut:
    message = await controller.reject_invitation(
        current_patient, user, invitation_id, _ip(request)
    )
    return StatusOut(message=message)


@router.post("/invitations/{invitation_id}/cancel", response_model=StatusOut)
async def cancel_invitation(
    invitation_id: uuid.UUID,
    request: Request,
    controller: FamilyControllerDep,
    current_patient: CurrentPatient,
    user: CanInviteFamily,
) -> StatusOut:
    message = await controller.cancel_invitation(
        current_patient, user, invitation_id, _ip(request)
    )
    return StatusOut(message=message)


@router.put("/shares/{member_patient_id}", response_model=StatusOut)
async def put_share(
    member_patient_id: uuid.UUID,
    request: Request,
    controller: FamilyControllerDep,
    current_patient: CurrentPatient,
    user: CanManageFamily,
) -> StatusOut:
    message = await controller.share(
        current_patient, user, member_patient_id, _ip(request)
    )
    return StatusOut(message=message)


@router.delete("/shares/{member_patient_id}", status_code=204)
async def delete_share(
    member_patient_id: uuid.UUID,
    request: Request,
    controller: FamilyControllerDep,
    current_patient: CurrentPatient,
    user: CanManageFamily,
) -> Response:
    await controller.unshare(current_patient, user, member_patient_id, _ip(request))
    return Response(status_code=204)


@router.post("/leave", response_model=StatusOut)
async def leave_group(
    request: Request,
    controller: FamilyControllerDep,
    current_patient: CurrentPatient,
    user: CanManageFamily,
) -> StatusOut:
    message = await controller.leave(current_patient, user, _ip(request))
    return StatusOut(message=message)


@router.delete("/members/{patient_id}", status_code=204)
async def remove_member(
    patient_id: uuid.UUID,
    request: Request,
    controller: FamilyControllerDep,
    current_patient: CurrentPatient,
    user: CanManageFamily,
) -> Response:
    await controller.remove_member(current_patient, user, patient_id, _ip(request))
    return Response(status_code=204)
