"""Reglas del spa editables por el administrador

Crea la tabla `ajustes` (una fila con recargo a domicilio, antelación mínima,
confirmación automática) y `horario_atencion` (un registro por día de la semana).
Los valores iniciales reproducen las reglas que antes estaban fijas en el código:
lunes a sábado de 7:00 a. m. a 8:00 p. m., recargo de $20.000.

Revision ID: 0003_reglas
Revises: 0002_rls
"""
from datetime import time

import sqlalchemy as sa
from alembic import op

revision = "0003_reglas"
down_revision = "0002_rls"
branch_labels = None
depends_on = None


def upgrade():
    ajustes = op.create_table(
        "ajustes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("permite_domicilio", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("recargo_domicilio", sa.Integer(), nullable=False, server_default="20000"),
        sa.Column("antelacion_minima_horas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("confirmacion_automatica", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    horario = op.create_table(
        "horario_atencion",
        sa.Column("dia", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("abierto", sa.Boolean(), nullable=False),
        sa.Column("apertura", sa.Time(), nullable=False),
        sa.Column("cierre", sa.Time(), nullable=False),
    )
    op.bulk_insert(ajustes, [{"id": 1, "permite_domicilio": True, "recargo_domicilio": 20000,
                              "antelacion_minima_horas": 0, "confirmacion_automatica": False}])
    op.bulk_insert(horario, [{"dia": d, "abierto": d < 6, "apertura": time(7, 0), "cierre": time(20, 0)}
                             for d in range(7)])

    if op.get_bind().dialect.name == "postgresql":
        for tabla in ("ajustes", "horario_atencion"):
            op.execute(f'ALTER TABLE public."{tabla}" ENABLE ROW LEVEL SECURITY')


def downgrade():
    op.drop_table("horario_atencion")
    op.drop_table("ajustes")
