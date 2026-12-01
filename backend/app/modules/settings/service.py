"""Auditoria y actor de los ajustes (el router compartido del SDK los invoca)."""

from typing import Any

from leo_sdk import LeoUser
from leo_sdk.settings_store import SettingsActor

from app.core import audit
from app.core.permissions import SETTINGS_UPDATED

UPDATE_TAG = SETTINGS_UPDATED


def actor_of(user: LeoUser) -> SettingsActor:
    return SettingsActor(user_id=user.id, username=user.username)


async def audit_update(
    user: LeoUser, key: str, before: Any, after: Any, reason: str
) -> None:
    """Evento `acuarius.settings.update` (valor anterior y nuevo, y el motivo)."""
    await audit.record(
        UPDATE_TAG,
        actor=user,
        entity_type="setting",
        entity_id=key,
        before={"value": before},
        after={"value": after},
        reason=reason,
    )
