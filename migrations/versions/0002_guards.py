"""Reject every forbidden status, station and defect."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    # The tables carry their schema: a temporary table would hide them otherwise.
    op.execute("""
create function guard_vehicle() returns trigger language plpgsql as $$
begin
  if tg_op = 'INSERT' then
    if new.status <> 'planned' or new.station <> 0 then
      raise exception 'a vehicle starts as planned, at station 0'
        using errcode = 'check_violation', constraint = 'vehicle_initial_state';
    end if;
    return new;
  end if;
  if new.status = old.status and new.station = old.station then
    return new;
  end if;
  if (old.status, new.status) not in (
    ('planned', 'in_assembly'), ('in_assembly', 'in_assembly'),
    ('in_assembly', 'in_testing'), ('in_testing', 'in_inspection'),
    ('in_inspection', 'released'), ('released', 'ready_for_sale'),
    ('in_assembly', 'in_rework'), ('in_testing', 'in_rework'),
    ('in_inspection', 'in_rework'), ('on_hold', 'in_rework'),
    ('in_rework', 'in_assembly'), ('in_rework', 'scrapped'),
    ('released', 'on_hold'), ('ready_for_sale', 'on_hold'),
    ('on_hold', 'in_inspection')
  ) then
    raise exception 'forbidden transition: % to %', old.status, new.status
      using errcode = 'check_violation', constraint = 'vehicle_transition';
  end if;
  if (new.status <> 'in_assembly' and new.station <> old.station)
     or (new.status = 'in_testing' and old.station <> 5)
     or (new.status = 'in_assembly' and new.station not between 1 and 5)
     or (new.status = 'in_assembly' and old.status = 'in_rework'
         and new.station > old.station)
     or (new.status = 'in_assembly' and old.status <> 'in_rework'
         and new.station <> old.station + 1) then
    raise exception 'station not allowed for %: % to %',
      new.status, old.station, new.station
      using errcode = 'check_violation', constraint = 'vehicle_station';
  end if;
  if new.status not in ('in_rework', 'on_hold', 'scrapped') and exists (
    select 1 from public.defect where vehicle_id = new.id and status = 'open'
  ) then
    raise exception 'vehicle % has open defects', new.number
      using errcode = 'check_violation', constraint = 'vehicle_open_defects';
  end if;
  return new;
end $$;
create trigger guard before insert or update on vehicle
  for each row execute function guard_vehicle();

create function guard_defect() returns trigger language plpgsql as $$
declare
  current_status text;
begin
  if tg_op = 'UPDATE' then
    if new.vehicle_id <> old.vehicle_id then
      raise exception 'a defect stays with its vehicle'
        using errcode = 'check_violation', constraint = 'defect_vehicle_fixed';
    end if;
    if old.status = 'open' or new.status = 'resolved' then
      return new;
    end if;
  end if;
  -- Writes the vehicle without changing it: whoever is advancing it waits, or fails
  -- if their transaction cannot see this defect. A lock alone would not stop those.
  update public.vehicle set status = status where id = new.vehicle_id
    returning status into current_status;
  if current_status in ('released', 'ready_for_sale', 'scrapped') then
    raise exception 'vehicle is %: put it on hold before opening a defect', current_status
      using errcode = 'check_violation', constraint = 'defect_vehicle_closed';
  end if;
  return new;
end $$;
create trigger guard before insert or update on defect
  for each row execute function guard_defect();
""")


def downgrade() -> None:
    op.execute("""
drop trigger guard on defect;
drop trigger guard on vehicle;
drop function guard_defect();
drop function guard_vehicle();
""")
