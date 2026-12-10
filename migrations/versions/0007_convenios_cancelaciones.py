"""Convenios institucionales y cancelaciones de las clientas (sanción y abono)

Revision ID: 0007_convenios
Revises: 0006_encuadre
"""
import sqlalchemy as sa
from alembic import op

revision = "0007_convenios"
down_revision = "0006_encuadre"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # Un valor nuevo de un ENUM de PostgreSQL debe agregarse fuera de la transacción.
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE reservationstatus ADD VALUE IF NOT EXISTS 'CANCELADO'")

    convenio = op.create_table(
        "convenio",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nombre", sa.String(length=150), nullable=False),
        sa.Column("sigla", sa.String(length=40), nullable=False),
        sa.Column("descuento", sa.Integer(), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.bulk_insert(convenio, [
        {"id": 1, "nombre": "Corporación Universitaria Autónoma de Nariño", "sigla": "AUNAR",
         "descuento": 15, "activo": True},
        {"id": 2, "nombre": "Universidad Santo Tomás Seccional Villavicencio", "sigla": "USTA Villavicencio",
         "descuento": 15, "activo": True},
    ])
    if bind.dialect.name == "postgresql":
        op.execute("SELECT setval(pg_get_serial_sequence('convenio', 'id'), 2)")
        op.execute('ALTER TABLE public."convenio" ENABLE ROW LEVEL SECURITY')

    with op.batch_alter_table("user") as batch:
        batch.add_column(sa.Column("convenio_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("convenio_estado", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("sancion_pendiente", sa.Integer(), nullable=False, server_default="0"))
        batch.create_foreign_key("fk_user_convenio", "convenio", ["convenio_id"], ["id"])

    with op.batch_alter_table("reservation") as batch:
        batch.add_column(sa.Column("descuento_convenio", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("sancion", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("abono_requerido", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("abono_recibido", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("cancelada_en", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("cancelacion_tardia", sa.Boolean(), nullable=False, server_default=sa.false()))

    with op.batch_alter_table("ajustes") as batch:
        batch.add_column(sa.Column("cancelacion_horas", sa.Integer(), nullable=False, server_default="12"))
        batch.add_column(sa.Column("sancion_valor", sa.Integer(), nullable=False, server_default="15000"))
        batch.add_column(sa.Column("abono_porcentaje", sa.Integer(), nullable=False, server_default="50"))


def downgrade():
    with op.batch_alter_table("ajustes") as batch:
        batch.drop_column("abono_porcentaje")
        batch.drop_column("sancion_valor")
        batch.drop_column("cancelacion_horas")
    with op.batch_alter_table("reservation") as batch:
        for col in ("cancelacion_tardia", "cancelada_en", "abono_recibido", "abono_requerido",
                    "sancion", "descuento_convenio"):
            batch.drop_column(col)
    with op.batch_alter_table("user") as batch:
        batch.drop_constraint("fk_user_convenio", type_="foreignkey")
        batch.drop_column("sancion_pendiente")
        batch.drop_column("convenio_estado")
        batch.drop_column("convenio_id")
    op.drop_table("convenio")
    # PostgreSQL no permite quitar un valor de un ENUM: 'CANCELADO' se conserva.
