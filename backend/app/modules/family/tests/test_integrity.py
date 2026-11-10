"""Integridad de la BD del modulo family: cada restriccion debe fallar al violarse."""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.account.models import Patient
from app.modules.family.models import (
    FamilyGroup,
    FamilyInvitation,
    FamilyMembership,
    FamilyShare,
)

NOW = datetime.now(UTC).replace(microsecond=0)
DAY = timedelta(days=1)


async def patient(session: AsyncSession, **overrides) -> Patient:
    created_patient = Patient(
        leo_user_id=overrides.get("leo_user_id", uuid4()),
        document_type=overrides.get("document_type", "CC"),
        document_number=overrides.get("document_number", uuid4().hex[:12]),
        birth_date=date(1990, 1, 1),
        display_name="Ana P. G.",
    )
    session.add(created_patient)
    await session.flush()
    return created_patient


async def group(session: AsyncSession, creator: Patient) -> FamilyGroup:
    family_group = FamilyGroup(created_by_patient_id=creator.id)
    session.add(family_group)
    await session.flush()
    return family_group


async def expect_violation(session: AsyncSession, obj, constraint: str) -> None:
    with pytest.raises(IntegrityError) as exc:
        async with session.begin_nested():
            session.add(obj)
            await session.flush()
    assert constraint in str(exc.value)


def membership(
    family_group, member_patient, status="active", **overrides
) -> FamilyMembership:
    if status != "active":
        overrides.setdefault("left_at", NOW + DAY)
    return FamilyMembership(
        group_id=family_group.id,
        patient_id=member_patient.id,
        status=status,
        joined_at=NOW,
        **overrides,
    )


def invitation(
    family_group, inviter, invitee, status="pending", **overrides
) -> FamilyInvitation:
    if status in ("accepted", "rejected", "cancelled"):
        overrides.setdefault("responded_at", NOW + DAY)
    return FamilyInvitation(
        group_id=family_group.id,
        inviter_patient_id=inviter.id,
        invitee_patient_id=invitee.id,
        status=status,
        expires_at=overrides.pop("expires_at", NOW + 7 * DAY),
        **overrides,
    )


def share(family_group, owner, viewer, **overrides) -> FamilyShare:
    return FamilyShare(
        group_id=family_group.id,
        owner_patient_id=owner.id,
        viewer_patient_id=viewer.id,
        granted_at=NOW,
        **overrides,
    )


# --- patients ---------------------------------------------------------------


async def test_patient_leo_user_id_unique(session):
    patient_a = await patient(session)
    dup = Patient(
        leo_user_id=patient_a.leo_user_id,
        document_type="CC",
        document_number="otro",
        birth_date=date(1991, 1, 1),
        display_name="Ana P. G.",
    )
    await expect_violation(session, dup, "uq_patients_leo_user_id")


async def test_patient_document_unique_together(session):
    patient_a = await patient(session)
    dup = Patient(
        leo_user_id=uuid4(),
        document_type=patient_a.document_type,
        document_number=patient_a.document_number,
        birth_date=date(1991, 1, 1),
        display_name="Ana P. G.",
    )
    await expect_violation(session, dup, "uq_patients_document_type")


async def test_patient_same_number_other_type_ok(session):
    patient_a = await patient(session)
    await patient(
        session, document_type="TI", document_number=patient_a.document_number
    )


async def test_patients_has_only_minimal_columns(session):
    cols = (
        (
            await session.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'patients'"
                )
            )
        )
        .scalars()
        .all()
    )
    assert set(cols) == {
        "id",
        "leo_user_id",
        "document_type",
        "document_number",
        "birth_date",
        "display_name",
        "created_at",
    }


# --- groups -----------------------------------------------------------------


async def test_group_dissolved_before_created_rejected(session):
    patient_a = await patient(session)
    family_group = FamilyGroup(
        created_by_patient_id=patient_a.id, created_at=NOW, dissolved_at=NOW - DAY
    )
    await expect_violation(
        session, family_group, "ck_family_groups_dissolved_after_created"
    )


async def test_group_requires_existing_creator(session):
    await expect_violation(
        session,
        FamilyGroup(created_by_patient_id=uuid4()),
        "fk_family_groups_created_by_patient_id_patients",
    )


# --- memberships ------------------------------------------------------------


async def test_second_active_membership_in_other_group_rejected(session):
    patient_a = await patient(session)
    first_group, second_group = (
        await group(session, patient_a),
        await group(session, patient_a),
    )
    session.add(membership(first_group, patient_a))
    await session.flush()
    await expect_violation(
        session,
        membership(second_group, patient_a),
        "uq_family_memberships_active_patient",
    )


async def test_second_active_membership_in_same_group_rejected(session):
    patient_a = await patient(session)
    family_group = await group(session, patient_a)
    session.add(membership(family_group, patient_a))
    await session.flush()
    await expect_violation(
        session,
        membership(family_group, patient_a),
        "uq_family_memberships_active_patient",
    )


async def test_new_active_allowed_after_leaving(session):
    patient_a = await patient(session)
    first_group, second_group = (
        await group(session, patient_a),
        await group(session, patient_a),
    )
    session.add_all(
        [
            membership(first_group, patient_a, "left"),
            membership(first_group, patient_a, "removed"),
        ]
    )
    session.add(membership(second_group, patient_a))
    await session.flush()


async def test_membership_invalid_status_rejected(session):
    patient_a = await patient(session)
    family_group = await group(session, patient_a)
    await expect_violation(
        session,
        membership(family_group, patient_a, "banned"),
        "fk_family_memberships_status_family_membership_statuses",
    )


async def test_active_membership_with_left_at_rejected(session):
    patient_a = await patient(session)
    family_group = await group(session, patient_a)
    await expect_violation(
        session,
        membership(family_group, patient_a, left_at=NOW + DAY),
        "ck_family_memberships_status_dates_coherent",
    )


@pytest.mark.parametrize("status", ["left", "removed"])
async def test_closed_membership_without_left_at_rejected(session, status):
    patient_a = await patient(session)
    family_group = await group(session, patient_a)
    member = membership(family_group, patient_a, status)
    member.left_at = None
    await expect_violation(
        session, member, "ck_family_memberships_status_dates_coherent"
    )


async def test_membership_left_before_joined_rejected(session):
    patient_a = await patient(session)
    family_group = await group(session, patient_a)
    await expect_violation(
        session,
        membership(family_group, patient_a, "left", left_at=NOW - DAY),
        "ck_family_memberships_left_after_joined",
    )


async def test_patient_with_memberships_cannot_be_deleted(session):
    patient_a = await patient(session)
    family_group = await group(session, patient_a)
    session.add(membership(family_group, patient_a))
    await session.flush()
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(
                text("DELETE FROM patients WHERE id = :i"), {"i": patient_a.id}
            )


# --- invitations ------------------------------------------------------------


async def test_duplicate_pending_invitation_rejected(session):
    patient_a, patient_b, patient_c = [await patient(session) for _ in range(3)]
    family_group = await group(session, patient_a)
    session.add(invitation(family_group, patient_a, patient_b))
    await session.flush()
    await expect_violation(
        session,
        invitation(family_group, patient_c, patient_b),
        "uq_family_invitations_pending_invitee",
    )


async def test_new_pending_allowed_after_resolution(session):
    patient_a, patient_b = await patient(session), await patient(session)
    family_group = await group(session, patient_a)
    session.add_all(
        [
            invitation(family_group, patient_a, patient_b, "rejected"),
            invitation(family_group, patient_a, patient_b, "expired"),
            invitation(family_group, patient_a, patient_b, "cancelled"),
            invitation(family_group, patient_a, patient_b),
        ]
    )
    await session.flush()


async def test_invitation_to_self_rejected(session):
    patient_a = await patient(session)
    family_group = await group(session, patient_a)
    await expect_violation(
        session,
        invitation(family_group, patient_a, patient_a),
        "ck_family_invitations_inviter_not_invitee",
    )


async def test_invitation_invalid_status_rejected(session):
    patient_a, patient_b = await patient(session), await patient(session)
    family_group = await group(session, patient_a)
    # El CHECK de coherencia estado/respuesta salta antes que la FK; basta con
    # que la BD rechace el codigo inexistente.
    await expect_violation(
        session,
        invitation(family_group, patient_a, patient_b, "maybe"),
        "ck_family_invitations_status_responded_coherent",
    )


async def test_referenced_status_code_cannot_be_deleted_from_catalog(session):
    patient_a, patient_b = await patient(session), await patient(session)
    family_group = await group(session, patient_a)
    session.add(invitation(family_group, patient_a, patient_b))
    await session.flush()
    with pytest.raises(IntegrityError) as exc:
        async with session.begin_nested():
            await session.execute(
                text("DELETE FROM family_invitation_statuses WHERE code = 'pending'")
            )
    assert "fk_family_invitations_status_family_invitation_statuses" in str(exc.value)


@pytest.mark.parametrize(
    ("table", "codes"),
    [
        ("family_membership_statuses", ["active", "left", "removed"]),
        (
            "family_invitation_statuses",
            ["pending", "accepted", "rejected", "cancelled", "expired"],
        ),
    ],
)
async def test_status_catalogs_seeded_with_same_codes(session, table, codes):
    rows = (
        await session.execute(
            text(f"SELECT code, name, is_active FROM {table} ORDER BY sort_order")
        )
    ).all()
    assert [row.code for row in rows] == codes
    assert all(row.name and row.is_active for row in rows)


async def test_pending_invitation_with_responded_at_rejected(session):
    patient_a, patient_b = await patient(session), await patient(session)
    family_group = await group(session, patient_a)
    await expect_violation(
        session,
        invitation(family_group, patient_a, patient_b, responded_at=NOW),
        "ck_family_invitations_status_responded_coherent",
    )


@pytest.mark.parametrize("status", ["accepted", "rejected", "cancelled"])
async def test_answered_invitation_without_responded_at_rejected(session, status):
    patient_a, patient_b = await patient(session), await patient(session)
    family_group = await group(session, patient_a)
    inv = invitation(family_group, patient_a, patient_b, status)
    inv.responded_at = None
    await expect_violation(
        session, inv, "ck_family_invitations_status_responded_coherent"
    )


async def test_invitation_expiry_before_creation_rejected(session):
    patient_a, patient_b = await patient(session), await patient(session)
    family_group = await group(session, patient_a)
    await expect_violation(
        session,
        invitation(
            family_group, patient_a, patient_b, created_at=NOW, expires_at=NOW - DAY
        ),
        "ck_family_invitations_expires_after_created",
    )


# --- shares -----------------------------------------------------------------


async def test_share_to_self_rejected(session):
    patient_a = await patient(session)
    family_group = await group(session, patient_a)
    await expect_violation(
        session,
        share(family_group, patient_a, patient_a),
        "ck_family_shares_owner_not_viewer",
    )


async def test_duplicate_active_share_rejected(session):
    patient_a, patient_b = await patient(session), await patient(session)
    family_group = await group(session, patient_a)
    session.add(share(family_group, patient_a, patient_b))
    await session.flush()
    await expect_violation(
        session,
        share(family_group, patient_a, patient_b),
        "uq_family_shares_active_owner_viewer",
    )


async def test_reverse_and_regrant_after_revoke_allowed(session):
    patient_a, patient_b = await patient(session), await patient(session)
    family_group = await group(session, patient_a)
    session.add_all(
        [
            share(family_group, patient_a, patient_b, revoked_at=NOW + DAY),
            share(family_group, patient_a, patient_b),
            share(family_group, patient_b, patient_a),
        ]
    )
    await session.flush()


async def test_share_revoked_before_granted_rejected(session):
    patient_a, patient_b = await patient(session), await patient(session)
    family_group = await group(session, patient_a)
    await expect_violation(
        session,
        share(family_group, patient_a, patient_b, revoked_at=NOW - DAY),
        "ck_family_shares_revoked_after_granted",
    )
