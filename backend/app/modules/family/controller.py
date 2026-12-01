"""Casos de uso del grupo familiar: limites de uso, reglas (`service`),
confirmacion de la transaccion (`repository`) y auditoria sin datos de salud."""

import uuid

from leo_sdk import LeoUser
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit, rate_limit, runtime_settings
from app.core.document_types import DocumentTypes
from app.core.permissions import FAMILY_INVITE, FAMILY_MANAGE, FAMILY_RESPOND
from app.modules.account.models import Patient
from app.modules.family import repository, service
from app.modules.family.names import DisplayNames
from app.modules.family.overview import build_overview
from app.modules.family.schemas import FamilyMeOut

MSG_JOINED = "Te uniste al grupo familiar."
MSG_REJECTED = "Invitación rechazada."
MSG_CANCELLED = "Invitación cancelada."
MSG_SHARED = "Ahora compartes tus resultados con esta persona."
MSG_LEFT = "Saliste del grupo familiar."


class FamilyController:
    def __init__(
        self,
        session: AsyncSession,
        names: DisplayNames,
        document_types: DocumentTypes,
    ) -> None:
        self._session = session
        self._names = names
        self._document_types = document_types

    async def overview(self, current_patient: Patient) -> FamilyMeOut:
        out = await build_overview(self._session, current_patient, self._names)
        await self._session.commit()  # persiste las expiraciones perezosas
        return out

    async def _check_invite_rate(self, patient_id: uuid.UUID, ip: str) -> None:
        limits = await runtime_settings.get_many(
            "family.invite_max_per_patient",
            "family.invite_max_per_ip",
            "family.invite_window_seconds",
        )
        rate_limit.enforce(
            "invite",
            (
                (f"patient:{patient_id}", limits["family.invite_max_per_patient"]),
                (f"ip:{ip}", limits["family.invite_max_per_ip"]),
            ),
            limits["family.invite_window_seconds"],
        )

    async def invite(
        self,
        current_patient: Patient,
        user: LeoUser,
        document_type: str,
        document_number: str,
        ip: str,
    ) -> None:
        await self._check_invite_rate(current_patient.id, ip)
        await service.invite(
            self._session,
            current_patient,
            document_type,
            document_number,
            self._document_types,
        )
        await repository.commit_or_conflict(self._session)
        # Auditoria SIN el documento consultado ni si la persona existe.
        await audit.record(
            FAMILY_INVITE,
            actor=user,
            entity_type="patient",
            entity_id=current_patient.id,
            after={"action": "invite"},
            ip=ip,
        )

    async def accept_invitation(
        self,
        current_patient: Patient,
        user: LeoUser,
        invitation_id: uuid.UUID,
        ip: str,
    ) -> str:
        invitation = await service.accept(self._session, current_patient, invitation_id)
        await repository.commit_or_conflict(self._session)
        await audit.record(
            FAMILY_RESPOND,
            actor=user,
            entity_type="family_invitation",
            entity_id=invitation.id,
            after={"action": "accept", "group_id": str(invitation.group_id)},
            ip=ip,
        )
        return MSG_JOINED

    async def reject_invitation(
        self,
        current_patient: Patient,
        user: LeoUser,
        invitation_id: uuid.UUID,
        ip: str,
    ) -> str:
        invitation = await service.reject(self._session, current_patient, invitation_id)
        await repository.commit_or_conflict(self._session)
        await audit.record(
            FAMILY_RESPOND,
            actor=user,
            entity_type="family_invitation",
            entity_id=invitation.id,
            after={"action": "reject"},
            ip=ip,
        )
        return MSG_REJECTED

    async def cancel_invitation(
        self,
        current_patient: Patient,
        user: LeoUser,
        invitation_id: uuid.UUID,
        ip: str,
    ) -> str:
        invitation = await service.cancel(self._session, current_patient, invitation_id)
        await repository.commit_or_conflict(self._session)
        await audit.record(
            FAMILY_INVITE,
            actor=user,
            entity_type="family_invitation",
            entity_id=invitation.id,
            after={"action": "cancel"},
            ip=ip,
        )
        return MSG_CANCELLED

    async def share(
        self,
        current_patient: Patient,
        user: LeoUser,
        member_patient_id: uuid.UUID,
        ip: str,
    ) -> str:
        share = await service.share(self._session, current_patient, member_patient_id)
        await repository.commit_or_conflict(self._session)
        await audit.record(
            FAMILY_MANAGE,
            actor=user,
            entity_type="family_share",
            entity_id=share.id,
            after={"action": "share", "viewer_patient_id": str(member_patient_id)},
            ip=ip,
        )
        return MSG_SHARED

    async def unshare(
        self,
        current_patient: Patient,
        user: LeoUser,
        member_patient_id: uuid.UUID,
        ip: str,
    ) -> None:
        revoked = await service.unshare(
            self._session, current_patient, member_patient_id
        )
        await repository.commit_or_conflict(self._session)
        await audit.record(
            FAMILY_MANAGE,
            actor=user,
            entity_type="patient",
            entity_id=member_patient_id,
            after={"action": "unshare", "revoked": revoked},
            ip=ip,
        )

    async def leave(self, current_patient: Patient, user: LeoUser, ip: str) -> str:
        dissolved = await service.leave(self._session, current_patient)
        await repository.commit_or_conflict(self._session)
        await audit.record(
            FAMILY_MANAGE,
            actor=user,
            entity_type="patient",
            entity_id=current_patient.id,
            after={"action": "leave", "dissolved": dissolved},
            ip=ip,
        )
        return MSG_LEFT

    async def remove_member(
        self,
        current_patient: Patient,
        user: LeoUser,
        patient_id: uuid.UUID,
        ip: str,
    ) -> None:
        await service.remove_member(self._session, current_patient, patient_id)
        await repository.commit_or_conflict(self._session)
        await audit.record(
            FAMILY_MANAGE,
            actor=user,
            entity_type="patient",
            entity_id=patient_id,
            after={"action": "remove_member"},
            ip=ip,
        )
