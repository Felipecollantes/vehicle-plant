"""Give the user `app` only what the application needs."""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    # Without a password: the person sets it. All databases of the server share the role.
    op.execute("""
do $$
begin
  if not exists (select from pg_roles where rolname = 'app') then
    create role app login;
  end if;
  execute format('revoke temporary on database %I from public', current_database());
end $$;
grant select, insert on vehicle, defect to app;
-- by column: what identifies a vehicle and the original words of a defect do not change
grant update (status, station) on vehicle to app;
grant update (component, kind, severity, photo, status) on defect to app;
grant select on audit_log, step_completion to app;
-- without the date: the database sets it, so nobody can write in the past
grant insert (vehicle_id, actor, action) on audit_log to app;
grant insert (vehicle_id, step_id, completed_by) on step_completion to app;
grant select on step to app;
""")


def downgrade() -> None:
    # The role stays: another database of the server may use it.
    op.execute("""
revoke all on vehicle, defect, audit_log, step_completion, step from app;
do $$
begin
  execute format('grant temporary on database %I to public', current_database());
end $$;
""")
