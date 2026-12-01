"""Resultados: se consultan a Incubus al momento (sin copias locales).

AUTORIZACION POR OBJETO: el documento consultado sale SIEMPRE del patient
resuelto en el servidor (la sesion o, con `patient_id`, un owner con share
activo hacia la sesion). El `order_number` nunca se confia solo: se exige que
figure en la lista de Incubus de ESE documento. Todo acceso se audita.
"""

import uuid
from typing import Any

import httpx
from leo_sdk import LeoUser
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit, runtime_settings
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.incubus import IncubusDelivery
from app.core.permissions import RESULTS_DOWNLOAD, RESULTS_VIEW
from app.modules.account.models import Patient
from app.modules.results import repository

MSG_NOT_FOUND = "Resultado no encontrado."


def _audit_after(current_patient: Patient, target: Patient) -> dict:
    return {"patient_id": str(target.id), "own": target.id == current_patient.id}


class ResultsController:
    def __init__(self, session: AsyncSession, incubus: IncubusDelivery) -> None:
        self._session = session
        self._incubus = incubus

    async def _resolve_target(
        self,
        current_patient: Patient,
        patient_id: uuid.UUID | None,
        user: LeoUser,
        tag: str,
        ip: str | None,
    ) -> Patient:
        """Paciente cuyos resultados se consultan. Sin share activo: 404 neutro
        (no revela si el paciente existe) y evento `denied`."""
        if patient_id is None or patient_id == current_patient.id:
            return current_patient
        target = await repository.find_patient(self._session, patient_id)
        if target is None or not await repository.viewer_can_see(
            self._session, current_patient.id, target.id
        ):
            await audit.record(
                tag,
                actor=user,
                result="denied",
                entity_type="patient",
                entity_id=patient_id,
                reason="Acceso a paciente sin comparticion activa.",
                ip=ip,
            )
            raise NotFoundError(MSG_NOT_FOUND)
        return target

    async def _ensure_owns(
        self,
        target: Patient,
        order_number: str,
        user: LeoUser,
        tag: str,
        ip: str | None,
    ) -> None:
        if not await self._incubus.owns_order(
            target.document_type, target.document_number, order_number
        ):
            await audit.record(
                tag,
                actor=user,
                result="denied",
                entity_type="order",
                entity_id=order_number,
                reason="Orden que no pertenece al paciente consultado.",
                ip=ip,
            )
            raise NotFoundError(MSG_NOT_FOUND)

    async def list_results(
        self,
        current_patient: Patient,
        user: LeoUser,
        patient_id: uuid.UUID | None,
        page: int,
        page_size: int,
        ip: str | None,
    ) -> dict:
        max_size = await runtime_settings.get("results.max_page_size")
        if page_size > max_size:
            raise ValidationAppError(
                "Revisa los datos enviados.",
                [
                    {
                        "field": "page_size",
                        "message": f"debe ser como máximo {max_size}",
                        "max": max_size,
                    }
                ],
            )
        target = await self._resolve_target(
            current_patient, patient_id, user, RESULTS_VIEW, ip
        )
        data = await self._incubus.list_orders(
            target.document_type, target.document_number, page, page_size
        )
        await audit.record(
            RESULTS_VIEW,
            actor=user,
            entity_type="patient",
            entity_id=target.id,
            after={**_audit_after(current_patient, target), "action": "list"},
        )
        return data

    async def get_result(
        self,
        current_patient: Patient,
        user: LeoUser,
        patient_id: uuid.UUID | None,
        order_number: str,
        ip: str | None,
    ) -> dict[str, Any]:
        target = await self._resolve_target(
            current_patient, patient_id, user, RESULTS_VIEW, ip
        )
        await self._ensure_owns(target, order_number, user, RESULTS_VIEW, ip)
        data = await self._incubus.get_order(order_number)
        if data is None:
            raise NotFoundError(MSG_NOT_FOUND)
        await audit.record(
            RESULTS_VIEW,
            actor=user,
            entity_type="order",
            entity_id=order_number,
            after=_audit_after(current_patient, target),
        )
        return data

    async def open_report(
        self,
        current_patient: Patient,
        user: LeoUser,
        patient_id: uuid.UUID | None,
        order_number: str,
        ip: str | None,
    ) -> httpx.Response:
        target = await self._resolve_target(
            current_patient, patient_id, user, RESULTS_DOWNLOAD, ip
        )
        await self._ensure_owns(target, order_number, user, RESULTS_DOWNLOAD, ip)
        upstream = await self._incubus.open_report(order_number)
        if upstream is None:
            raise NotFoundError(MSG_NOT_FOUND)
        await audit.record(
            RESULTS_DOWNLOAD,
            actor=user,
            entity_type="order",
            entity_id=order_number,
            after=_audit_after(current_patient, target),
        )
        return upstream
