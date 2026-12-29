"""Find the rows of a vehicle, and the stopped vehicles, without reading whole tables."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    # Why each one, and what was discarded: docs/performance.md
    op.execute("""
create index audit_log_vehicle on audit_log (vehicle_id);
create index defect_vehicle on defect (vehicle_id);
create index defect_open on defect (vehicle_id) where status = 'open';
create index vehicle_unfinished on vehicle (id) include (station)
  where status not in ('ready_for_sale', 'scrapped');
""")


def downgrade() -> None:
    op.execute(
        "drop index audit_log_vehicle, defect_vehicle, defect_open, vehicle_unfinished"
    )
