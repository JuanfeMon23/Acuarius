"""Dobles de prueba: Leo (sesion, auditoria, aprovisionamiento) e Incubus
(entrega) sobre `httpx.MockTransport`, y el cliente HTTP contra la app."""

import json
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from leo_sdk import (
    LeoError,
    LeoUnavailableError,
    LeoUser,
    PasswordPolicy,
    UserProfile,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import rate_limit, runtime_settings
from app.core.database import get_session
from app.core.document_types import DocumentTypes, get_document_types
from app.core.incubus import IncubusDelivery, get_incubus
from app.core.incubus_catalogs import IncubusCatalogs, get_incubus_catalogs
from app.core.leo import auth
from app.core.leo import catalog as leo_catalog
from app.core.service_client import ServiceClient
from app.main import app
from app.modules.account.leo_users import LeoUsers, get_leo_users
from app.modules.account.router import get_recovery_sessions


@dataclass
class FakeLeo:
    """Sesion actual (`user=None` -> 401) y eventos de auditoria recibidos."""

    user: LeoUser | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    # Autogestion delegada: llamadas recibidas y error a lanzar (`LeoError`).
    profile_calls: list[dict[str, Any]] = field(default_factory=list)
    password_calls: list[dict[str, Any]] = field(default_factory=list)
    fail_with: Exception | None = None
    # Politica de contrasenas que publica Leo; `policy_down` simula Leo caido.
    policy: PasswordPolicy = field(default_factory=PasswordPolicy)
    policy_down: bool = False
    policy_calls: int = 0

    def login(self, tags: Any = None, user_id: UUID | None = None) -> LeoUser:
        self.user = make_leo_user(leo_catalog.tags if tags is None else tags, user_id)
        return self.user


def make_leo_user(tags: Any, user_id: UUID | None = None) -> LeoUser:
    return LeoUser(
        id=user_id or uuid4(),
        username="paciente",
        name="Paciente Uno",
        first_name="Paciente",
        last_name="Uno",
        email="paciente@example.com",
        permissions=frozenset(tags),
        session_id=uuid4(),
        access_token="token-falso",
        jkt="jkt-falso",
    )


@pytest.fixture
def leo(monkeypatch: pytest.MonkeyPatch) -> FakeLeo:
    fake = FakeLeo()

    async def ingest_audit(payload: dict[str, Any]) -> None:
        fake.events.append(payload)

    async def current_user() -> LeoUser:
        if fake.user is None:
            raise LeoError("not_authenticated", "Inicia sesión para continuar.", 401)
        return fake.user

    async def update_user_profile(token: str, **fields: Any) -> UserProfile:
        fake.profile_calls.append({"token": token, **fields})
        if fake.fail_with:
            raise fake.fail_with
        fake_user = fake.user
        assert fake_user is not None
        return UserProfile(
            first_name=fields.get("first_name") or fake_user.first_name,
            last_name=fields.get("last_name") or fake_user.last_name,
            email=fields.get("email") or fake_user.email,
            username=fake_user.username,
        )

    async def change_user_password(token: str, current: str, new: str) -> None:
        fake.password_calls.append({"token": token, "current": current, "new": new})
        if fake.fail_with:
            raise fake.fail_with

    async def password_policy() -> PasswordPolicy:
        fake.policy_calls += 1
        if fake.policy_down:
            raise LeoUnavailableError()
        return fake.policy

    monkeypatch.setattr(auth.client, "password_policy", password_policy)
    monkeypatch.setattr(auth.client, "ingest_audit", ingest_audit)
    monkeypatch.setattr(auth.client, "update_user_profile", update_user_profile)
    monkeypatch.setattr(auth.client, "change_user_password", change_user_password)
    app.dependency_overrides[auth.current_user] = current_user
    app.dependency_overrides[auth.current_person] = current_user
    auth.audit._queue.clear()
    yield fake
    app.dependency_overrides.pop(auth.current_user, None)
    app.dependency_overrides.pop(auth.current_person, None)


@dataclass
class FakeIncubus:
    """Entrega de Incubus: ordenes por documento, codigos validos y llamadas."""

    orders: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    codes: dict[tuple, dict] = field(default_factory=dict)
    consumed: set[tuple] = field(default_factory=set)
    calls: list[str] = field(default_factory=list)
    rate_limited: bool = False
    down: bool = False
    # `GET /api/v1/catalogs/{slug}`: filas por slug (estados de orden, marcas).
    catalogs: dict[str, list[dict]] = field(
        default_factory=lambda: {
            "queue-statuses": [
                {
                    "code": "finalizada",
                    "name": "Finalizada",
                    "sort_order": 20,
                    "is_active": True,
                    "is_terminal": True,
                },
                {
                    "code": "en_proceso",
                    "name": "En proceso",
                    "sort_order": 10,
                    "is_active": True,
                    "is_terminal": False,
                },
            ],
            "result-flags": [
                {
                    "code": "H",
                    "name": "Alto",
                    "sort_order": 10,
                    "is_active": True,
                    "variant": "danger",
                    "show_in_report": True,
                },
                {
                    "code": "N",
                    "name": "Normal",
                    "sort_order": 5,
                    "is_active": True,
                    "variant": "success",
                    "show_in_report": False,
                },
            ],
        }
    )

    def add_activation(self, code, doc_type, doc_number, birth, **person) -> None:
        self.codes[(code, doc_type, doc_number, birth)] = {
            "first_name": "Ana",
            "second_name": "Maria",
            "first_last_name": "Perez",
            "second_last_name": "Gomez",
            "document_type": doc_type,
            "document_number": doc_number,
            "birth_date": birth,
            **person,
        }

    def owner_of(self, order_number: str) -> tuple[str, str] | None:
        return next(
            (
                key
                for key, order_numbers in self.orders.items()
                if order_number in order_numbers
            ),
            None,
        )

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(f"{request.method} {path}")
        if self.down:
            return httpx.Response(503)
        base = "/api/v1/delivery"
        if request.method == "POST" and path == f"{base}/activation/verify":
            if self.rate_limited:
                return httpx.Response(429, json={"code": "rate_limited"})
            body = json.loads(request.content)
            key = (
                body["code"],
                body["document_type"],
                body["document_number"],
                body["birth_date"],
            )
            if key in self.codes and key not in self.consumed:
                self.consumed.add(key)
                return httpx.Response(200, json=self.codes[key])
            return httpx.Response(404, json={"code": "not_found"})
        if path.startswith("/api/v1/catalogs/"):
            return httpx.Response(
                200, json=self.catalogs.get(path.rsplit("/", 1)[1], [])
            )
        parts = path.removeprefix(base).strip("/").split("/")
        if parts[0] == "patients" and parts[-1] == "orders":
            numbers = self.orders.get((parts[1], parts[2]), [])
            page = int(request.url.params["page"])
            size = int(request.url.params["page_size"])
            chunk = numbers[(page - 1) * size : page * size]
            return httpx.Response(
                200,
                json={
                    "items": [
                        {"order_number": number, "status": "finalizada"}
                        for number in chunk
                    ],
                    "page": page,
                    "page_size": size,
                    "total": len(numbers),
                },
            )
        if parts[0] == "orders":
            owner = self.owner_of(parts[1])
            if owner is None:
                return httpx.Response(404)
            if parts[-1] == "report.pdf":
                return httpx.Response(
                    200,
                    content=b"%PDF-1.4 DOC-" + owner[1].encode(),
                    headers={"content-type": "application/pdf"},
                )
            return httpx.Response(
                200, json={"order_number": parts[1], "document_number": owner[1]}
            )
        return httpx.Response(404)


@dataclass
class FakeLeoUsers:
    """`POST /users/service/patients` de Leo."""

    mode: str = "ok"  # ok | conflict | weak | down
    bodies: list[dict] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/users/service/patients"
        self.bodies.append(json.loads(request.content))
        if self.mode == "conflict":
            return httpx.Response(409, json={"code": "conflict", "message": "x"})
        if self.mode == "weak":
            return httpx.Response(
                422,
                json={
                    "code": "validation_error",
                    "message": "Contraseña débil.",
                    "details": [{"field": "password", "message": "es muy común"}],
                },
            )
        if self.mode == "down":
            return httpx.Response(503)
        return httpx.Response(
            201, json={"id": str(uuid4()), "username": self.bodies[-1]["username"]}
        )


@dataclass
class FakeLeoDocumentTypes:
    """`GET /document-types` de Leo: catalogo con activos e inactivos; `down`
    simula Leo caido; `calls` cuenta las consultas (prueba de cache)."""

    items: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {"code": "TI", "name": "Tarjeta de identidad", "sort_order": 30},
            {"code": "CC", "name": "Cédula de ciudadanía", "sort_order": 10},
            {"code": "CE", "name": "Cédula de extranjería", "sort_order": 20},
            {"code": "OLD", "name": "Obsoleto", "sort_order": 90, "is_active": False},
        ]
    )
    down: bool = False
    calls: int = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/v1/document-types"
        self.calls += 1
        if self.down:
            return httpx.Response(503)
        return httpx.Response(
            200, json=[{"is_active": True, **item} for item in self.items]
        )


@pytest.fixture
def setting(monkeypatch: pytest.MonkeyPatch):
    """`setting("clave", valor)` fija un ajuste solo para esta prueba (en la
    cache del store; la BD no se toca)."""

    def _set(key: str, value: Any) -> None:
        runtime_settings.store.registry.get(key).coerce(value)
        runtime_settings.store._cache[key] = (value, float("inf"))

    yield _set
    runtime_settings.store.invalidate()


@pytest.fixture
def incubus() -> FakeIncubus:
    return FakeIncubus()


@pytest.fixture
def leo_users() -> FakeLeoUsers:
    return FakeLeoUsers()


@pytest.fixture
def leo_document_types() -> FakeLeoDocumentTypes:
    return FakeLeoDocumentTypes()


@pytest_asyncio.fixture
async def client(
    session: AsyncSession,
    leo: FakeLeo,
    incubus: FakeIncubus,
    leo_users: FakeLeoUsers,
    leo_document_types: FakeLeoDocumentTypes,
) -> AsyncGenerator[AsyncClient]:
    incubus_client = ServiceClient(
        "http://incubus.test",
        audience="incubus",
        transport=httpx.MockTransport(incubus.handler),
    )
    inc = IncubusDelivery(incubus_client)
    catalogs = IncubusCatalogs.from_client(incubus_client)
    users = LeoUsers(
        ServiceClient(
            "http://leo.test/api/v1",
            audience="leo",
            transport=httpx.MockTransport(leo_users.handler),
        )
    )

    document_types = DocumentTypes(
        ServiceClient(
            "http://leo.test/api/v1",
            audience="leo",
            transport=httpx.MockTransport(leo_document_types.handler),
        )
    )

    async def _session() -> AsyncGenerator[AsyncSession]:
        yield session

    # Sesion propia de recuperacion, sobre la misma conexion de prueba (savepoint).
    recovery_maker = async_sessionmaker(
        bind=session.bind,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_recovery_sessions] = lambda: recovery_maker
    app.dependency_overrides[get_incubus] = lambda: inc
    app.dependency_overrides[get_leo_users] = lambda: users
    app.dependency_overrides[get_document_types] = lambda: document_types
    app.dependency_overrides[get_incubus_catalogs] = lambda: catalogs
    rate_limit.reset()
    transport = ASGITransport(app=app, client=("203.0.113.9", 5000))
    async with AsyncClient(
        transport=transport, base_url="http://acuarius.test"
    ) as client:
        yield client
    for dep in (
        get_session,
        get_recovery_sessions,
        get_incubus,
        get_leo_users,
        get_document_types,
        get_incubus_catalogs,
    ):
        app.dependency_overrides.pop(dep, None)
