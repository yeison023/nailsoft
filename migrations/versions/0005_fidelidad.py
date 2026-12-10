"""Programa de fidelidad: descuento tras N citas del mismo servicio con máximo D días entre ellas

Revision ID: 0005_fidelidad
Revises: 0004_imagen
"""
import sqlalchemy as sa
from alembic import op

revision = "0005_fidelidad"
down_revision = "0004_imagen"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("ajustes") as batch:
        batch.add_column(sa.Column("fidelidad_activa", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column("fidelidad_cantidad", sa.Integer(), nullable=False, server_default="6"))
        batch.add_column(sa.Column("fidelidad_descuento", sa.Integer(), nullable=False, server_default="30"))
        batch.add_column(sa.Column("fidelidad_dias", sa.Integer(), nullable=False, server_default="30"))
    with op.batch_alter_table("reservation") as batch:
        batch.add_column(sa.Column("descuento_fidelidad", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    with op.batch_alter_table("reservation") as batch:
        batch.drop_column("descuento_fidelidad")
    with op.batch_alter_table("ajustes") as batch:
        batch.drop_column("fidelidad_dias")
        batch.drop_column("fidelidad_descuento")
        batch.drop_column("fidelidad_cantidad")
        batch.drop_column("fidelidad_activa")
