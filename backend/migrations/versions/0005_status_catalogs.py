"""status and reason catalogs replace CHECK tuples

Tres catalogos (estado de membresia, estado de invitacion, motivo de
recuperacion de activacion) con `code` estable, nombre visible, `sort_order` e
`is_active`; semilla con los mismos codigos que tenian los CHECK. Las columnas
`status`/`reason` pasan a FK sobre `code` (se ensanchan a varchar(64) para
igualar el tipo) y los CHECK `*_valid` se eliminan. Los CHECK de coherencia
(`status_dates_coherent`, `status_responded_coherent`) se conservan: dependen de
codigos de sistema. `document_type` no tiene catalogo ni CHECK: su dueno es Leo.
El downgrade restaura los CHECK y borra los catalogos.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-09 10:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: str | Sequence[str] | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (tabla, tabla que la usa, columna, CHECK previo, valores semilla (code, nombre))
CATALOGS = (
    (
        'family_membership_statuses',
        'family_memberships',
        'status',
        'ck_family_memberships_status_valid',
        "status IN ('active', 'left', 'removed')",
        16,
        (('active', 'Activa'), ('left', 'Salió'), ('removed', 'Retirada')),
    ),
    (
        'family_invitation_statuses',
        'family_invitations',
        'status',
        'ck_family_invitations_status_valid',
        "status IN ('pending', 'accepted', 'rejected', 'cancelled', 'expired')",
        16,
        (
            ('pending', 'Pendiente'),
            ('accepted', 'Aceptada'),
            ('rejected', 'Rechazada'),
            ('cancelled', 'Cancelada'),
            ('expired', 'Vencida'),
        ),
    ),
    (
        'activation_recovery_reasons',
        'activation_recovery',
        'reason',
        'ck_activation_recovery_reason_valid',
        "reason IN ('leo_conflict', 'leo_weak_password', 'leo_unavailable', 'db_error')",
        32,
        (
            ('leo_conflict', 'Conflicto con Leo'),
            ('leo_weak_password', 'Contraseña débil'),
            ('leo_unavailable', 'Leo no disponible'),
            ('db_error', 'Error de base de datos'),
        ),
    ),
)


def upgrade() -> None:
    """Upgrade schema."""
    for table, user, column, check, _, _, rows in CATALOGS:
        catalog = op.create_table(
            table,
            sa.Column('code', sa.String(length=64), nullable=False),
            sa.Column('name', sa.String(length=255), nullable=False),
            sa.Column('sort_order', sa.Integer(), server_default=sa.text('0'), nullable=False),
            sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
            sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
            sa.PrimaryKeyConstraint('id', name=op.f(f'pk_{table}')),
            sa.UniqueConstraint('code', name=op.f(f'uq_{table}_code')),
        )
        op.bulk_insert(
            catalog,
            [
                {'code': code, 'name': name, 'sort_order': (index + 1) * 10}
                for index, (code, name) in enumerate(rows)
            ],
        )
        op.drop_constraint(op.f(check), user, type_='check')
        op.alter_column(user, column, type_=sa.String(length=64), existing_nullable=False)
        op.create_foreign_key(
            op.f(f'fk_{user}_{column}_{table}'), user, table, [column], ['code']
        )
        op.create_index(op.f(f'ix_{user}_{column}'), user, [column], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    for table, user, column, check, condition, old_length, _ in reversed(CATALOGS):
        op.drop_index(op.f(f'ix_{user}_{column}'), table_name=user)
        op.drop_constraint(op.f(f'fk_{user}_{column}_{table}'), user, type_='foreignkey')
        op.alter_column(user, column, type_=sa.String(length=old_length), existing_nullable=False)
        op.create_check_constraint(op.f(check), user, condition)
        op.drop_table(table)
