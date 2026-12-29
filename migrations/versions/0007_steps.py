"""Add the invented steps of each station."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.execute("""
insert into step (station, description, manual_section) values
  (1, 'Fix the battery to the floor', 'M1 §1.1'),
  (1, 'Connect the battery cables', 'M1 §1.2'),
  (2, 'Mount the front motor', 'M1 §2.1'),
  (2, 'Mount the brakes', 'M1 §2.2'),
  (3, 'Fit the four doors', 'M2 §3.1'),
  (3, 'Fit the windscreen', 'M2 §3.2'),
  (4, 'Fix the seats', 'M2 §4.1'),
  (4, 'Connect the dashboard', 'M2 §4.2'),
  (5, 'Mount the wheels', 'M3 §5.1'),
  (5, 'Fill the brake fluid', 'M3 §5.2');
""")


def downgrade() -> None:
    # Only those of this file. If one is already marked this fails, and loses nothing.
    op.execute("""
delete from step where description in (
  'Fix the battery to the floor', 'Connect the battery cables',
  'Mount the front motor', 'Mount the brakes',
  'Fit the four doors', 'Fit the windscreen',
  'Fix the seats', 'Connect the dashboard',
  'Mount the wheels', 'Fill the brake fluid'
)
""")
