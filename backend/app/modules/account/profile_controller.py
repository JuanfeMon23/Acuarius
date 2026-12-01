"""Autogestion del paciente: perfil y contrasena, en nombre del usuario.

Proxy 1:1 a Leo (`LeoClient.update_user_profile` / `change_user_password`) con
el access token de la propia sesion; jamas se acepta un id ni un token del
cuerpo. Acuarius no guarda correo ni contrasena: solo `patients.display_name`.
Las contrasenas viajan como `SecretStr` y no se registran en logs/auditoria.
"""

import logging
from typing import Any

from leo_sdk import InvalidTokenError, LeoError, LeoUser, TooManyAttemptsError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit, rate_limit, runtime_settings
from app.core.exceptions import AppError, RateLimitedError, UpstreamError
from app.core.leo import auth
from app.core.password_policy import enforce_password
from app.core.permissions import ACCOUNT_PASSWORD_CHANGED, ACCOUNT_PROFILE_UPDATED
from app.modules.account import repository
from app.modules.account.display_name import derive_display_name
from app.modules.account.exceptions import ForwardedLeoError
from app.modules.account.leo_users import _safe_details
from app.modules.account.models import Patient
from app.modules.account.schemas import (
    PasswordChangeInput,
    ProfileOutput,
    ProfileUpdateInput,
)

logger = logging.getLogger("app.account.profile")

PROFILE_TAG = ACCOUNT_PROFILE_UPDATED
PASSWORD_TAG = ACCOUNT_PASSWORD_CHANGED

# codigo de Leo -> (estado, mensaje propio). Mensajes fijos: no se reenvia texto
# de Leo (podria traer detalles internos).
_FORWARDED: dict[str, tuple[int, str]] = {
    "current_password_required": (
        422,
        "Para cambiar el correo debes indicar tu contraseña actual.",
    ),
    "invalid_current_password": (403, "La contraseña actual no es correcta."),
    "invalid_credentials": (403, "La contraseña actual no es correcta."),
    "duplicate": (409, "Ese correo ya está en uso."),
    "weak_password": (422, "La nueva contraseña no cumple los requisitos."),
    "same_password": (422, "La nueva contraseña debe ser distinta de la actual."),
    "validation_error": (422, "Revisa los datos enviados."),
}


def _translate(exc: LeoError) -> AppError:
    if isinstance(exc, InvalidTokenError) and exc.is_user_token:
        return ForwardedLeoError(
            401, "not_authenticated", "Inicia sesión para continuar."
        )
    if isinstance(exc, TooManyAttemptsError):
        retry = exc.retry_after
        return RateLimitedError(
            "Demasiados intentos. Inténtalo de nuevo más tarde.",
            {"retry_after_seconds": retry} if retry else None,
            headers={"Retry-After": str(retry)} if retry else None,
        )
    known = _FORWARDED.get(exc.code)
    if known is None:
        logger.warning("leo_profile_error code=%s status=%s", exc.code, exc.status_code)
        return UpstreamError(
            "No se pudo completar la operación en este momento. Inténtalo de nuevo."
        )
    details: Any = None
    if exc.code == "duplicate":
        details = {"field": "email"}
    elif exc.code in ("weak_password", "validation_error"):
        details = _safe_details(exc.details) or None
    elif exc.code == "current_password_required":
        details = {"field": "current_password"}
    return ForwardedLeoError(known[0], exc.code, known[1], details)


async def _check_rate_limit(user: LeoUser) -> None:
    limits = await runtime_settings.get_many(
        "profile.max_per_user", "profile.window_seconds"
    )
    rate_limit.enforce(
        "profile",
        ((f"user:{user.id}", limits["profile.max_per_user"]),),
        limits["profile.window_seconds"],
    )


def read_profile(user: LeoUser) -> ProfileOutput:
    return ProfileOutput(
        first_name=user.first_name or user.name,
        last_name=user.last_name,
        email=user.email,
        username=user.username,
    )


class ProfileController:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def update_profile(
        self,
        body: ProfileUpdateInput,
        user: LeoUser,
        patient: Patient,
        ip: str | None,
    ) -> ProfileOutput:
        await _check_rate_limit(user)
        changed = ",".join(
            field
            for field in ("first_name", "last_name", "email")
            if getattr(body, field) is not None
        )
        try:
            profile = await auth.client.update_user_profile(
                user.access_token,
                first_name=body.first_name,
                last_name=body.last_name,
                email=body.email,
                current_password=(
                    body.current_password.get_secret_value()
                    if body.current_password
                    else None
                ),
            )
        except LeoError as exc:
            await audit.record(
                PROFILE_TAG,
                actor=user,
                entity_type="patient",
                entity_id=patient.id,
                result="error",
                reason=exc.code,
                ip=ip,
            )
            raise _translate(exc) from None
        auth.sessions.forget(user.access_token)
        if body.first_name is not None or body.last_name is not None:
            await repository.update_display_name(
                self._session,
                patient,
                derive_display_name(
                    {
                        "first_name": profile.first_name,
                        "first_last_name": profile.last_name,
                    }
                ),
            )
        await audit.record(
            PROFILE_TAG,
            actor=user,
            entity_type="patient",
            entity_id=patient.id,
            after={"fields": changed},
            ip=ip,
        )
        return ProfileOutput(
            first_name=profile.first_name,
            last_name=profile.last_name,
            email=profile.email,
            username=profile.username,
        )

    async def change_password(
        self,
        body: PasswordChangeInput,
        user: LeoUser,
        patient: Patient,
        ip: str | None,
    ) -> None:
        await _check_rate_limit(user)
        await enforce_password(body.new_password.get_secret_value(), "new_password")
        try:
            await auth.client.change_user_password(
                user.access_token,
                body.current_password.get_secret_value(),
                body.new_password.get_secret_value(),
            )
        except LeoError as exc:
            await audit.record(
                PASSWORD_TAG,
                actor=user,
                entity_type="patient",
                entity_id=patient.id,
                result="error",
                reason=exc.code,
                ip=ip,
            )
            raise _translate(exc) from None
        await audit.record(
            PASSWORD_TAG,
            actor=user,
            entity_type="patient",
            entity_id=patient.id,
            ip=ip,
        )
