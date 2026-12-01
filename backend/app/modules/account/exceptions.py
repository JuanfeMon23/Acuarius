"""Errores del modulo account que el nucleo traduce a respuesta HTTP."""

from typing import Any

from app.core.exceptions import AppError


class ActivationFailed(AppError):
    """Respuesta UNICA ante cualquier fallo de verificacion: no distingue codigo
    vencido, usado, documento o fecha incorrectos ni paciente ya registrado."""

    status_code = 400
    code = "activation_failed"

    def __init__(self) -> None:
        super().__init__(
            "No fue posible activar la cuenta con los datos ingresados. Verifica "
            "el código y tus datos, o consulta con el laboratorio."
        )


class ActivationNeedsRecovery(AppError):
    """El codigo ya se consumio pero la cuenta no se pudo crear."""

    status_code = 409
    code = "activation_recovery"

    def __init__(self, reference: str, message: str | None = None) -> None:
        super().__init__(
            message
            or "No pudimos terminar de crear tu cuenta. Tu código ya fue validado: "
            "comunícate con el laboratorio indicando la referencia para que lo "
            "resuelvan.",
            {"reference": reference},
        )


class ForwardedLeoError(AppError):
    """Error de Leo reenviado con estado y mensaje propios (nunca el de Leo)."""

    def __init__(
        self, status_code: int, code: str, message: str, details: Any = None
    ) -> None:
        super().__init__(message, details)
        self.status_code = status_code
        self.code = code
