"""Grupo familiar: flujo feliz y ataques (IDOR, enumeracion, carreras, expiracion)."""

import json
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import permissions as perms
from app.core import rate_limit
from app.modules.account.models import Patient
from app.modules.family import service
from app.modules.family.access import can_view
from app.modules.family.models import (
    FamilyGroup,
    FamilyInvitation,
    FamilyMembership,
    FamilyShare,
)
from app.testing import FakeLeo

API = "/api/v1/family"
NEUTRAL = {"message": "Si la persona está registrada, recibirá la invitación."}
NOW = datetime(2026, 10, 22, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _reset_limiter():
    rate_limit.reset()


async def mk(session: AsyncSession, doc: str) -> Patient:
    patient = Patient(
        leo_user_id=uuid4(),
        document_type="CC",
        document_number=doc,
        birth_date=date(1990, 1, 1),
        display_name="Ana P. G.",
    )
    session.add(patient)
    await session.flush()
    return patient


async def mk_group(session, creator: Patient, *others: Patient) -> FamilyGroup:
    family_group = FamilyGroup(created_by_patient_id=creator.id)
    session.add(family_group)
    await session.flush()
    for patient in (creator, *others):
        session.add(
            FamilyMembership(
                group_id=family_group.id,
                patient_id=patient.id,
                status="active",
                joined_at=NOW,
            )
        )
    await session.flush()
    return family_group


async def mk_share(
    session, family_group, owner: Patient, viewer: Patient
) -> FamilyShare:
    share = FamilyShare(
        group_id=family_group.id,
        owner_patient_id=owner.id,
        viewer_patient_id=viewer.id,
        granted_at=NOW,
    )
    session.add(share)
    await session.flush()
    return share


async def mk_invitation(
    session, family_group, inviter, invitee, **overrides
) -> FamilyInvitation:
    created = overrides.pop("created_at", datetime.now(UTC))
    inv = FamilyInvitation(
        group_id=family_group.id,
        inviter_patient_id=inviter.id,
        invitee_patient_id=invitee.id,
        status="pending",
        created_at=created,
        expires_at=overrides.pop("expires_at", created + timedelta(days=7)),
    )
    session.add(inv)
    await session.flush()
    return inv


def login(leo: FakeLeo, patient: Patient) -> None:
    leo.login(user_id=patient.leo_user_id)


async def invite(client, doc: str, doc_type: str = "CC"):
    return await client.post(
        f"{API}/invitations", json={"document_type": doc_type, "document_number": doc}
    )


async def active_of(session, patient: Patient) -> list[FamilyMembership]:
    return list(
        (
            await session.execute(
                select(FamilyMembership).where(
                    FamilyMembership.patient_id == patient.id,
                    FamilyMembership.status == "active",
                )
            )
        ).scalars()
    )


# --- invitar ----------------------------------------------------------------


@pytest.mark.parametrize("document_type", ["OLD", "ZZ"])
async def test_invite_with_unknown_or_inactive_document_type_is_422(
    client, session, leo, document_type
):
    patient = await mk(session, "1")
    login(leo, patient)
    response = await invite(client, "2", document_type)
    assert response.status_code == 422
    assert response.json()["details"][0]["field"] == "document_type"
    assert await active_of(session, patient) == []


async def test_invite_creates_group_and_pending_invitation(client, session, leo):
    patient_a, patient_b = await mk(session, "1"), await mk(session, "2")
    login(leo, patient_a)
    response = await invite(client, "2")
    assert response.status_code == 202 and response.json() == NEUTRAL
    overview = (await client.get(f"{API}/me")).json()
    assert [member["is_me"] for member in overview["group"]["members"]] == [True]
    assert overview["group"]["created_by_me"] is True
    assert len(overview["invitations_sent"]) == 1
    assert overview["display_name"] == "Tú"
    login(leo, patient_b)
    got = (await client.get(f"{API}/me")).json()
    inv = got["invitations_received"][0]
    assert inv["inviter_display_name"] == "Ana P. G."
    text = json.dumps(got)
    assert "Perez" not in text and "paciente@example.com" not in text
    assert "document" not in text


async def test_invite_response_identical_for_every_case(client, session, leo):
    patient_a, _patient_b, patient_c, patient_d, _patient_e = [
        await mk(session, str(i)) for i in range(5)
    ]
    await mk_group(session, patient_c, patient_d)  # c y d en otro grupo
    login(leo, patient_a)
    responses = [
        await invite(client, "999"),  # no existe
        await invite(client, "1"),  # existe y libre
        await invite(client, "0"),  # uno mismo
        await invite(client, "2"),  # ya en otro grupo
        await invite(client, "1"),  # repetida
    ]
    assert {
        (response.status_code, json.dumps(response.json())) for response in responses
    } == {(202, json.dumps(NEUTRAL))}
    overview = (await client.get(f"{API}/me")).json()
    assert len(overview["invitations_sent"]) == 1  # solo la valida


async def test_cannot_invite_active_member_of_other_group(client, session, leo):
    patient_a, patient_c, patient_d = (
        await mk(session, "1"),
        await mk(session, "2"),
        await mk(session, "3"),
    )
    await mk_group(session, patient_c, patient_d)
    login(leo, patient_a)
    await invite(client, "3")
    count = (
        await session.execute(
            select(FamilyInvitation).where(
                FamilyInvitation.invitee_patient_id == patient_d.id
            )
        )
    ).all()
    assert count == []


async def test_invite_expires_in_seven_days(client, session, leo):
    patient_a, _patient_b = await mk(session, "1"), await mk(session, "2")
    login(leo, patient_a)
    await invite(client, "2")
    inv = (await session.execute(select(FamilyInvitation))).scalar_one()
    assert (
        timedelta(days=6, hours=23)
        < inv.expires_at - inv.created_at
        <= timedelta(days=7)
    )


async def test_max_ten_pending_per_group(client, session, leo):
    patient_a = await mk(session, "0")
    others = [await mk(session, f"x{i}") for i in range(11)]
    login(leo, patient_a)
    for other_patient in others[:10]:
        assert (await invite(client, other_patient.document_number)).status_code == 202
    response = await invite(client, others[10].document_number)
    assert response.status_code == 409 and "10" in response.json()["message"]


async def test_invite_rate_limited(client, session, leo):
    patient_a = await mk(session, "0")
    login(leo, patient_a)
    for i in range(20):
        assert (await invite(client, f"nope{i}")).status_code == 202
    response = await invite(client, "nope-last")
    assert response.status_code == 429 and "Retry-After" in response.headers


async def test_only_active_member_invites_from_own_group(client, session, leo):
    """Quien salio del grupo no invita al grupo anterior: crea uno propio."""
    patient_a, patient_b, _patient_c = (
        await mk(session, "1"),
        await mk(session, "2"),
        await mk(session, "3"),
    )
    family_group = await mk_group(session, patient_a, patient_b)
    login(leo, patient_b)
    assert (await client.post(f"{API}/leave")).status_code == 200
    await invite(client, "3")
    inv = (await session.execute(select(FamilyInvitation))).scalar_one()
    assert inv.group_id != family_group.id


# --- aceptar / rechazar / cancelar -----------------------------------------


async def test_accept_creates_membership_and_shares_nothing(client, session, leo):
    patient_a, patient_b = await mk(session, "1"), await mk(session, "2")
    family_group = await mk_group(session, patient_a)
    inv = await mk_invitation(session, family_group, patient_a, patient_b)
    login(leo, patient_b)
    response = await client.post(f"{API}/invitations/{inv.id}/accept")
    assert response.status_code == 200
    assert len(await active_of(session, patient_b)) == 1
    assert not await can_view(session, patient_b.id, patient_a.id)
    assert not await can_view(session, patient_a.id, patient_b.id)
    assert (await session.execute(select(FamilyShare))).all() == []
    assert leo.events


async def test_accept_foreign_invitation_is_404(client, session, leo):
    patient_a, patient_b, patient_c = (
        await mk(session, "1"),
        await mk(session, "2"),
        await mk(session, "3"),
    )
    family_group = await mk_group(session, patient_a)
    inv = await mk_invitation(session, family_group, patient_a, patient_b)
    for who in (patient_c, patient_a):  # un tercero y el propio invitador
        login(leo, who)
        for action in ("accept", "reject"):
            response = await client.post(f"{API}/invitations/{inv.id}/{action}")
            assert response.status_code == 404
    unknown = await client.post(f"{API}/invitations/{uuid4()}/accept")
    assert unknown.status_code == 404
    assert unknown.json()["message"] == response.json()["message"]
    assert await active_of(session, patient_c) == []
    await session.refresh(inv)
    assert inv.status == "pending"


async def test_accept_when_in_another_group_is_readable_409(client, session, leo):
    patient_a, patient_b, patient_c = (
        await mk(session, "1"),
        await mk(session, "2"),
        await mk(session, "3"),
    )
    await mk_group(session, patient_c, patient_b)
    family_group = await mk_group(session, patient_a)
    inv = await mk_invitation(session, family_group, patient_a, patient_b)
    login(leo, patient_b)
    response = await client.post(f"{API}/invitations/{inv.id}/accept")
    assert response.status_code == 409
    assert response.json()["message"] == service.MSG_ALREADY_IN_GROUP
    assert "sal de él primero" in response.json()["message"]


async def test_double_group_race_loses_on_unique_index(
    client, session, leo, monkeypatch
):
    """Dos aceptaciones concurrentes pasan el chequeo previo; el indice unico
    deja pasar solo una y la otra recibe 409 legible (no 500)."""
    patient_a, patient_b, patient_c = (
        await mk(session, "1"),
        await mk(session, "2"),
        await mk(session, "3"),
    )
    first_group, second_group = (
        await mk_group(session, patient_a),
        await mk_group(session, patient_c),
    )
    inv1 = await mk_invitation(session, first_group, patient_a, patient_b)
    inv2 = await mk_invitation(session, second_group, patient_c, patient_b)
    login(leo, patient_b)
    assert (await client.post(f"{API}/invitations/{inv1.id}/accept")).status_code == 200

    async def stale_check(_session, _patient_id):  # la otra peticion aun no veia nada
        return None

    monkeypatch.setattr(service, "my_membership", stale_check)
    response = await client.post(f"{API}/invitations/{inv2.id}/accept")
    assert response.status_code == 409
    assert response.json()["message"] == service.MSG_ALREADY_IN_GROUP
    monkeypatch.undo()
    assert len(await active_of(session, patient_b)) == 1
    await session.refresh(inv2)
    assert inv2.status == "pending"


async def test_expired_invitation_cannot_be_accepted(client, session, leo):
    patient_a, patient_b = await mk(session, "1"), await mk(session, "2")
    family_group = await mk_group(session, patient_a)
    old = datetime.now(UTC) - timedelta(days=8)
    inv = await mk_invitation(
        session, family_group, patient_a, patient_b, created_at=old
    )
    login(leo, patient_b)
    response = await client.post(f"{API}/invitations/{inv.id}/accept")
    assert response.status_code == 409 and "expiró" in response.json()["message"]
    assert await active_of(session, patient_b) == []
    await session.refresh(inv)
    assert inv.status == "expired"


async def test_expired_marked_lazily_on_me(client, session, leo):
    patient_a, patient_b = await mk(session, "1"), await mk(session, "2")
    family_group = await mk_group(session, patient_a)
    inv = await mk_invitation(
        session,
        family_group,
        patient_a,
        patient_b,
        created_at=datetime.now(UTC) - timedelta(days=8),
    )
    login(leo, patient_b)
    assert (await client.get(f"{API}/me")).json()["invitations_received"] == []
    await session.refresh(inv)
    assert inv.status == "expired"


async def test_reject_and_state_conflicts(client, session, leo):
    patient_a, patient_b = await mk(session, "1"), await mk(session, "2")
    family_group = await mk_group(session, patient_a)
    inv = await mk_invitation(session, family_group, patient_a, patient_b)
    login(leo, patient_b)
    assert (await client.post(f"{API}/invitations/{inv.id}/reject")).status_code == 200
    again = await client.post(f"{API}/invitations/{inv.id}/accept")
    assert again.status_code == 409
    assert await active_of(session, patient_b) == []


async def test_cancel_only_by_inviter(client, session, leo):
    patient_a, patient_b, patient_c = (
        await mk(session, "1"),
        await mk(session, "2"),
        await mk(session, "3"),
    )
    family_group = await mk_group(session, patient_a, patient_c)
    inv = await mk_invitation(session, family_group, patient_a, patient_b)
    for who in (patient_b, patient_c):  # el invitado y otro miembro del grupo
        login(leo, who)
        response = await client.post(f"{API}/invitations/{inv.id}/cancel")
        assert response.status_code == 404
    login(leo, patient_a)
    assert (await client.post(f"{API}/invitations/{inv.id}/cancel")).status_code == 200
    login(leo, patient_b)
    assert (await client.post(f"{API}/invitations/{inv.id}/accept")).status_code == 409


# --- compartir --------------------------------------------------------------


async def test_share_and_unshare_idempotent_and_visible(client, session, leo):
    patient_a, patient_b = await mk(session, "1"), await mk(session, "2")
    await mk_group(session, patient_a, patient_b)
    login(leo, patient_a)
    assert not await can_view(session, patient_b.id, patient_a.id)
    for _ in range(2):  # idempotente
        assert (await client.put(f"{API}/shares/{patient_b.id}")).status_code == 200
    assert await can_view(session, patient_b.id, patient_a.id)
    assert not await can_view(session, patient_a.id, patient_b.id)  # no es reciproco
    overview = (await client.get(f"{API}/me")).json()
    assert [share["patient_id"] for share in overview["shares_given"]] == [
        str(patient_b.id)
    ]
    login(leo, patient_b)
    overview = (await client.get(f"{API}/me")).json()
    assert [share["patient_id"] for share in overview["shares_received"]] == [
        str(patient_a.id)
    ]
    login(leo, patient_a)
    for _ in range(2):
        assert (await client.delete(f"{API}/shares/{patient_b.id}")).status_code == 204
    assert not await can_view(session, patient_b.id, patient_a.id)
    revoked = (await session.execute(select(FamilyShare))).scalars().all()
    assert len(revoked) == 1 and revoked[0].revoked_at is not None


async def test_share_with_member_of_other_group_is_404(client, session, leo):
    patient_a, patient_b, patient_c = (
        await mk(session, "1"),
        await mk(session, "2"),
        await mk(session, "3"),
    )
    await mk_group(session, patient_a, patient_b)
    await mk_group(session, patient_c, await mk(session, "4"))
    login(leo, patient_a)
    for target in (patient_c.id, uuid4(), patient_a.id):
        response = await client.put(f"{API}/shares/{target}")
        assert response.status_code == 404
    assert (await session.execute(select(FamilyShare))).all() == []
    assert not await can_view(session, patient_c.id, patient_a.id)


async def test_share_without_group_is_404(client, session, leo):
    patient_a, patient_b = await mk(session, "1"), await mk(session, "2")
    login(leo, patient_a)
    assert (await client.put(f"{API}/shares/{patient_b.id}")).status_code == 404


async def test_cannot_revoke_someone_elses_share(client, session, leo):
    patient_a, patient_b, patient_c = (
        await mk(session, "1"),
        await mk(session, "2"),
        await mk(session, "3"),
    )
    family_group = await mk_group(session, patient_a, patient_b, patient_c)
    await mk_share(session, family_group, patient_a, patient_b)  # a comparte con b
    login(leo, patient_c)  # c intenta revocar a->b: solo toca c->b (nada)
    assert (await client.delete(f"{API}/shares/{patient_b.id}")).status_code == 204
    login(leo, patient_b)  # b intenta revocar lo que a le comparte: solo toca b->a
    assert (await client.delete(f"{API}/shares/{patient_a.id}")).status_code == 204
    assert await can_view(session, patient_b.id, patient_a.id)
    login(leo, patient_c)
    assert (await client.delete(f"{API}/shares/{uuid4()}")).status_code == 404


# --- salir / quitar ---------------------------------------------------------


async def test_leave_revokes_shares_and_keeps_group_with_one(client, session, leo):
    patient_a, patient_b, patient_c = (
        await mk(session, "1"),
        await mk(session, "2"),
        await mk(session, "3"),
    )
    family_group = await mk_group(session, patient_a, patient_b, patient_c)
    await mk_share(session, family_group, patient_a, patient_b)
    await mk_share(session, family_group, patient_b, patient_a)
    await mk_share(session, family_group, patient_a, patient_c)
    login(leo, patient_b)
    assert (await client.post(f"{API}/leave")).status_code == 200
    assert not await can_view(session, patient_b.id, patient_a.id)
    assert not await can_view(session, patient_a.id, patient_b.id)
    assert await can_view(
        session, patient_c.id, patient_a.id
    )  # lo ajeno a b sigue intacto
    login(leo, patient_a)
    await client.post(f"{API}/leave")
    await session.refresh(family_group)
    assert family_group.dissolved_at is None  # queda c solo: el grupo se mantiene
    assert not await can_view(session, patient_c.id, patient_a.id)
    login(leo, patient_c)
    await client.post(f"{API}/leave")
    await session.refresh(family_group)
    assert family_group.dissolved_at is not None
    assert (await client.post(f"{API}/leave")).status_code == 404
    membership = (
        await session.execute(
            select(FamilyMembership).where(FamilyMembership.patient_id == patient_b.id)
        )
    ).scalar_one()
    assert membership.status == "left" and membership.left_at is not None


async def test_remove_member_only_creator_and_blocks_visibility(client, session, leo):
    patient_a, patient_b, patient_c = (
        await mk(session, "1"),
        await mk(session, "2"),
        await mk(session, "3"),
    )
    family_group = await mk_group(session, patient_a, patient_b, patient_c)
    await mk_share(session, family_group, patient_b, patient_a)
    await mk_share(session, family_group, patient_a, patient_b)
    login(leo, patient_b)  # no es creador
    assert (await client.delete(f"{API}/members/{patient_c.id}")).status_code == 403
    assert len(await active_of(session, patient_c)) == 1
    login(leo, patient_a)
    assert await can_view(session, patient_a.id, patient_b.id)
    assert (await client.delete(f"{API}/members/{patient_b.id}")).status_code == 204
    assert not await can_view(
        session, patient_a.id, patient_b.id
    )  # el removido ya no ve
    assert not await can_view(session, patient_b.id, patient_a.id)
    assert await active_of(session, patient_b) == []
    for target in (
        patient_a.id,
        uuid4(),
        patient_b.id,
    ):  # uno mismo, desconocido, ya removido
        assert (await client.delete(f"{API}/members/{target}")).status_code == 404
    # un grupo ajeno no se toca
    patient_d, patient_e = await mk(session, "4"), await mk(session, "5")
    await mk_group(session, patient_d, patient_e)
    assert (await client.delete(f"{API}/members/{patient_e.id}")).status_code == 404
    assert len(await active_of(session, patient_e)) == 1


# --- permisos y auditoria ---------------------------------------------------


async def test_requires_family_tags(client, session, leo):
    patient_a = await mk(session, "1")
    leo.login(tags=[perms.RESULTS_VIEW], user_id=patient_a.leo_user_id)
    assert (await client.get(f"{API}/me")).status_code == 403
    assert (await invite(client, "2")).status_code == 403
    assert (await client.post(f"{API}/leave")).status_code == 403
    leo.user = None
    assert (await client.get(f"{API}/me")).status_code == 401


async def test_actions_are_audited_without_health_or_document_data(
    client, session, leo
):
    patient_a, _patient_b = await mk(session, "1"), await mk(session, "20203030")
    login(leo, patient_a)
    await invite(client, "20203030")
    inv = (await session.execute(select(FamilyInvitation))).scalar_one()
    await client.post(f"{API}/invitations/{inv.id}/cancel")
    await client.post(f"{API}/leave")
    blob = json.dumps(leo.events, default=str)
    assert "20203030" not in blob
    tags = {event.get("action_tag") or event.get("action") for event in leo.events}
    assert perms.FAMILY_INVITE in tags and perms.FAMILY_MANAGE in tags


async def test_ttl_and_max_pending_come_from_settings(client, session, leo, setting):
    setting("family.invitation_ttl_days", 3)
    setting("family.max_pending_per_group", 2)
    patient_a = await mk(session, "0")
    others = [await mk(session, f"y{i}") for i in range(3)]
    login(leo, patient_a)
    for other_patient in others[:2]:
        assert (await invite(client, other_patient.document_number)).status_code == 202
    invs = (await session.execute(select(FamilyInvitation))).scalars().all()
    assert all(
        timedelta(days=2, hours=23) < i.expires_at - i.created_at <= timedelta(days=3)
        for i in invs
    )
    response = await invite(client, others[2].document_number)
    assert (
        response.status_code == 409 and "2 invitaciones" in response.json()["message"]
    )


async def test_invite_limits_come_from_settings(client, session, leo, setting):
    setting("family.invite_max_per_patient", 5)
    patient_a = await mk(session, "0")
    login(leo, patient_a)
    for i in range(5):
        assert (await invite(client, f"nope{i}")).status_code == 202
    assert (await invite(client, "nope-last")).status_code == 429
