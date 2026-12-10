"""Foto de muestra por servicio

Revision ID: 0004_imagen
Revises: 0003_reglas
"""
import sqlalchemy as sa
from alembic import op

revision = "0004_imagen"
down_revision = "0003_reglas"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("service") as batch:
        batch.add_column(sa.Column("imagen", sa.LargeBinary(), nullable=True))
        batch.add_column(sa.Column("imagen_tipo", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("imagen_version", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    with op.batch_alter_table("service") as batch:
        batch.drop_column("imagen_version")
        batch.drop_column("imagen_tipo")
        batch.drop_column("imagen")
