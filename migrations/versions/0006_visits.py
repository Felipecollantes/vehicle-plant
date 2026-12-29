"""Number each visit of a vehicle to a station, so that old marks do not count."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    # The database writes both numbers: `app` has no permission on these columns.
    # If a step was already marked twice this stops at the index, and loses nothing:
    # before this migration nobody but the administrator could create steps.
    op.execute("""
alter table vehicle add column visit int not null default 0;
alter table step_completion add column visit int not null default 0;
create unique index step_completion_once
  on step_completion (vehicle_id, visit, step_id);

create function count_visit() returns trigger language plpgsql as $$
begin
  if new.status = 'in_assembly'
     and (new.status, new.station) <> (old.status, old.station) then
    new.visit := old.visit + 1;
  end if;
  return new;
end $$;
create trigger count_visit before update on vehicle
  for each row execute function count_visit();

create function copy_visit() returns trigger language plpgsql as $$
begin
  -- Without a vehicle, the foreign key rejects it afterwards.
  new.visit := coalesce(
    (select visit from public.vehicle where id = new.vehicle_id), 0);
  return new;
end $$;
create trigger copy_visit before insert on step_completion
  for each row execute function copy_visit();
""")


def downgrade() -> None:
    op.execute("""
drop trigger copy_visit on step_completion;
drop trigger count_visit on vehicle;
drop function copy_visit();
drop function count_visit();
drop index step_completion_once;
alter table step_completion drop column visit;
alter table vehicle drop column visit;
""")
