"""Rutas `/api/v1/settings` (router compartido del SDK + permisos de Leo y
auditoria de Acuarius)."""

from leo_sdk.settings_store import SettingsRouterDeps, build_settings_router

from app.core import runtime_settings
from app.core.leo import auth
from app.core.permissions import SETTINGS_EDIT, SETTINGS_EDIT_SECURITY, SETTINGS_VIEW
from app.modules.settings import service

router = build_settings_router(
    runtime_settings.store,
    SettingsRouterDeps(
        view_dep=auth.require_action(SETTINGS_VIEW),
        edit_dep=auth.require_action(SETTINGS_EDIT),
        edit_security_dep=auth.require_action(SETTINGS_EDIT_SECURITY),
        audit=service.audit_update,
        actor_of=service.actor_of,
    ),
)
