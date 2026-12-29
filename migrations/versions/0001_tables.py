"""Create the first tables of the plant."""

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("""
create table vehicle (
  id bigint generated always as identity primary key,
  number text not null unique,
  model text not null,
  manual_version text not null,
  status text not null default 'planned',
  station int not null default 0
);
create table step (
  id bigint generated always as identity primary key,
  station int not null check (station between 1 and 5),
  description text not null,
  manual_section text not null
);
-- a vehicle that returns from rework may complete the same step again
create table step_completion (
  id bigint generated always as identity primary key,
  vehicle_id bigint not null references vehicle (id),
  step_id bigint not null references step (id),
  completed_by text not null,
  completed_at timestamptz not null default now()
);
-- description keeps the original words; the empty columns are filled in later
create table defect (
  id bigint generated always as identity primary key,
  vehicle_id bigint not null references vehicle (id),
  description text not null check (description <> ''),
  component text,
  kind text,
  severity text,
  photo text,
  status text not null default 'open' check (status in ('open', 'resolved'))
);
create table audit_log (
  id bigint generated always as identity primary key,
  vehicle_id bigint not null references vehicle (id),
  actor text not null,
  action text not null,
  happened_at timestamptz not null default now()
);
""")


def downgrade() -> None:
    op.execute("drop table audit_log, defect, step_completion, step, vehicle")
