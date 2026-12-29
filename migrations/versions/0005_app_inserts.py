"""Stop `app` from choosing the number of a row, or the status of a new one."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.execute("""
revoke insert on vehicle, defect from app;
grant insert (number, model, manual_version) on vehicle to app;
grant insert (vehicle_id, description, component, kind, severity, photo) on defect
  to app;
""")


def downgrade() -> None:
    # Taking back the permission on the table also takes back those by column.
    op.execute("""
revoke insert on vehicle, defect from app;
grant insert on vehicle, defect to app;
""")
