"""Activar Row Level Security en PostgreSQL (Supabase)

Supabase publica las tablas del esquema public a través de su API REST
(PostgREST) con la clave anónima. Activando RLS sin políticas, esa API no
puede leer ni escribir nada; la app sigue funcionando porque se conecta con
el rol dueño de las tablas (postgres), que no está sujeto a RLS.

Revision ID: 0002_rls
Revises: 162949a016bd
"""
from alembic import op

revision = "0002_rls"
down_revision = "162949a016bd"
branch_labels = None
depends_on = None

TABLAS = ("service", "user", "reservation", "alembic_version")


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for tabla in TABLAS:
        op.execute(f'ALTER TABLE public."{tabla}" ENABLE ROW LEVEL SECURITY')


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for tabla in TABLAS:
        op.execute(f'ALTER TABLE public."{tabla}" DISABLE ROW LEVEL SECURITY')
