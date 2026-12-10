"""Encuadre de la foto del servicio (posición y acercamiento)

Revision ID: 0006_encuadre
Revises: 0005_fidelidad
"""
import sqlalchemy as sa
from alembic import op

revision = "0006_encuadre"
down_revision = "0005_fidelidad"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("service") as batch:
        batch.add_column(sa.Column("imagen_pos_x", sa.Integer(), nullable=False, server_default="50"))
        batch.add_column(sa.Column("imagen_pos_y", sa.Integer(), nullable=False, server_default="50"))
        batch.add_column(sa.Column("imagen_zoom", sa.Integer(), nullable=False, server_default="100"))


def downgrade():
    with op.batch_alter_table("service") as batch:
        batch.drop_column("imagen_zoom")
        batch.drop_column("imagen_pos_y")
        batch.drop_column("imagen_pos_x")
