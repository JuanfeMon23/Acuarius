"""Casos de uso de account: alta con codigo de activacion (publica), cuenta de
la sesion y politica de contrasenas."""

import logging
import uuid

from leo_sdk import LeoUser
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import audit, rate_limit, runtime_settings
from app.core.document_types import DocumentTypes
from app.core.exceptions import UpstreamError
from app.core.incubus import IncubusDelivery
from app.core.password_policy import current_policy, enforce_password
from app.core.permissions import ACCOUNT_ACTIVATED
from app.modules.account import repository
from app.modules.account.display_name import derive_display_name
from app.modules.account.exceptions import ActivationFailed, ActivationNeedsRecovery
from app.modules.account.leo_users import (
    InvalidAccountData,
    LeoUsers,
    UsernameOrEmailTaken,
)
from app.modules.account.models import ActivationRecovery, Patient
from app.modules.account.schemas import (
    ActivateInput,
    ActivateOutput,
    MeOutput,
    PasswordPolicyOutput,
)

logger = logging.getLogger("app.account")

ACTIVATE_TAG = ACCOUNT_ACTIVATED
POLICY_WINDOW_SECONDS = 60


def build_me(patient: Patient, user: LeoUser) -> MeOutput:
    return MeOutput(
        patient_id=str(patient.id),
        username=user.username,
        name=user.name,
        email=user.email,
        document_type=patient.document_type,
        document_number=patient.document_number,
        birth_date=patient.birth_date,
        display_name=patient.display_name,
    )


async def read_password_policy(ip: str) -> PasswordPolicyOutput:
    """PUBLICA: la politica vigente de Leo (activacion y perfil la muestran).
    Limitada por IP."""
    limit = await runtime_settings.get("account.public_policy_per_window")
    rate_limit.enforce("policy", ((f"ip:{ip}", limit),), POLICY_WINDOW_SECONDS)
    policy = await current_policy()
    return PasswordPolicyOutput(**policy.model_dump())


class ActivationController:
    def __init__(
        self,
        session: AsyncSession,
        incubus: IncubusDelivery,
        leo_users: LeoUsers,
        recovery_sessions: async_sessionmaker[AsyncSession],
        document_types: DocumentTypes,
    ) -> None:
        self._session = session
        self._incubus = incubus
        self._leo_users = leo_users
        self._recovery_sessions = recovery_sessions
        self._document_types = document_types

    async def _recovery(
        self,
        reason: str,
        doc_type: str,
        doc_number: str,
        message: str | None = None,
    ) -> ActivationNeedsRecovery:
        """Caso para recuperacion manual: se persiste en `activation_recovery`
        con sesion y commit propios. Se loguea SOLO referencia y motivo: ni
        documento, ni nombre, ni correo, ni contrasena. Si el insert falla, se
        loguea y la referencia se devuelve igual."""
        reference = uuid.uuid4().hex[:12]
        logger.error("activation_recovery reference=%s reason=%s", reference, reason)
        try:
            await repository.save_recovery(
                self._recovery_sessions,
                ActivationRecovery(
                    reference=reference,
                    reason=reason,
                    patient_document_type=doc_type.strip().upper(),
                    patient_document_number=doc_number.strip(),
                ),
            )
        except Exception:
            logger.exception(
                "activation_recovery_persist_failed reference=%s reason=%s",
                reference,
                reason,
            )
        return ActivationNeedsRecovery(reference, message)

    async def _check_rate_limit(self, ip: str, doc_type: str, doc_number: str) -> None:
        limits = await runtime_settings.get_many(
            "activation.max_per_ip_doc",
            "activation.max_per_doc",
            "activation.max_per_ip",
            "activation.window_seconds",
        )
        doc = f"{doc_type}:{doc_number}"
        rate_limit.enforce(
            "activation",
            (
                (f"ipdoc:{ip}:{doc}", limits["activation.max_per_ip_doc"]),
                (f"doc:{doc}", limits["activation.max_per_doc"]),
                (f"ip:{ip}", limits["activation.max_per_ip"]),
            ),
            limits["activation.window_seconds"],
        )

    async def activate(self, body: ActivateInput, ip: str) -> ActivateOutput:
        doc_number = body.document_number
        await self._check_rate_limit(ip, body.document_type.upper(), doc_number)
        doc_type = await self._document_types.require_active(body.document_type)
        await enforce_password(body.password.get_secret_value(), "password")

        # Ya registrado: misma respuesta neutra y el codigo NO se consume.
        if await repository.patient_exists(self._session, doc_type, doc_number):
            raise ActivationFailed

        data = await self._incubus.verify_activation(
            {
                "code": body.code,
                "document_type": doc_type,
                "document_number": doc_number,
                "birth_date": body.birth_date.isoformat(),
            }
        )
        if data is None:
            raise ActivationFailed

        # --- desde aqui el codigo YA esta consumido ---
        first = " ".join(
            filter(None, [data.get("first_name"), data.get("second_name")])
        )
        last = " ".join(
            filter(None, [data.get("first_last_name"), data.get("second_last_name")])
        )
        try:
            created = await self._leo_users.create_patient(
                {
                    "username": body.username,
                    "email": body.email,
                    "password": body.password.get_secret_value(),
                    "document_type": doc_type,
                    "document_number": doc_number,
                    "first_name": first,
                    "last_name": last,
                }
            )
        except UsernameOrEmailTaken:
            raise await self._recovery(
                "leo_conflict",
                doc_type,
                doc_number,
                "Ese usuario o correo no está disponible. Tu código ya fue "
                "validado: comunícate con el laboratorio indicando la referencia.",
            ) from None
        except InvalidAccountData as exc:
            # Contrasena rechazada por Leo -> weak_password; otro campo (usuario/
            # correo) se trata como conflicto de cuenta.
            reason = (
                "leo_weak_password"
                if any(detail.get("field") == "password" for detail in exc.details)
                else "leo_conflict"
            )
            raise await self._recovery(
                reason, doc_type, doc_number, exc.message
            ) from None
        except UpstreamError:
            raise await self._recovery(
                "leo_unavailable", doc_type, doc_number
            ) from None

        try:
            patient = Patient(
                leo_user_id=created.id,
                document_type=doc_type,
                document_number=doc_number,
                birth_date=body.birth_date,
                display_name=derive_display_name(data),
            )
            await repository.add_patient(self._session, patient)
        except IntegrityError:
            await repository.rollback(self._session)
            raise await self._recovery("db_error", doc_type, doc_number) from None

        await audit.record(
            ACTIVATE_TAG,
            actor=None,
            entity_type="patient",
            entity_id=patient.id,
            after={"activation": "completed"},
            ip=ip,
        )
        return ActivateOutput(username=created.username)
