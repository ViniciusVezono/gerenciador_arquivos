"""table_users

Cria a tabela users e liga images.user_id a ela.

Revision ID: c3a1f9d27b10
Revises: 834afa49e57d
Create Date: 2026-12-08 12:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3a1f9d27b10'
down_revision: Union[str, None] = '834afa49e57d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Imagens antigas pertencem a usuários do Clerk e não podem ser ligadas à
    # tabela nova. A migration não apaga nada sozinha: ela para e pede o script.
    old_images = op.get_bind().execute(sa.text('SELECT count(*) FROM images')).scalar()
    if old_images:
        raise RuntimeError(
            f'Há {old_images} imagem(ns) antiga(s) no banco. Nada foi alterado. '
            'Para apagá-las (irreversível), siga a seção '
            '"Limpeza dos dados antigos" do README.'
        )

    op.create_table(
        'users',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.alter_column('images', 'user_id', existing_type=sa.String(), type_=sa.String(length=36), existing_nullable=False)
    op.create_foreign_key('fk_images_user_id_users', 'images', 'users', ['user_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint('fk_images_user_id_users', 'images', type_='foreignkey')
    op.alter_column('images', 'user_id', existing_type=sa.String(length=36), type_=sa.String(), existing_nullable=False)
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.drop_table('users')
