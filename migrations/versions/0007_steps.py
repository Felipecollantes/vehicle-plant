"""Add the invented steps of each station, in Spanish: the operator reads them."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.execute("""
insert into step (station, description, manual_section) values
  (1, 'Fijar la batería al suelo', 'M1 §1.1'),
  (1, 'Conectar los cables de la batería', 'M1 §1.2'),
  (2, 'Montar el motor delantero', 'M1 §2.1'),
  (2, 'Montar los frenos', 'M1 §2.2'),
  (3, 'Colocar las cuatro puertas', 'M2 §3.1'),
  (3, 'Colocar el parabrisas', 'M2 §3.2'),
  (4, 'Fijar los asientos', 'M2 §4.1'),
  (4, 'Conectar el salpicadero', 'M2 §4.2'),
  (5, 'Montar las ruedas', 'M3 §5.1'),
  (5, 'Llenar el líquido de frenos', 'M3 §5.2');
""")


def downgrade() -> None:
    # Only those of this file. If one is already marked this fails, and loses nothing.
    op.execute("""
delete from step where (station, description, manual_section) in (
  (1, 'Fijar la batería al suelo', 'M1 §1.1'),
  (1, 'Conectar los cables de la batería', 'M1 §1.2'),
  (2, 'Montar el motor delantero', 'M1 §2.1'),
  (2, 'Montar los frenos', 'M1 §2.2'),
  (3, 'Colocar las cuatro puertas', 'M2 §3.1'),
  (3, 'Colocar el parabrisas', 'M2 §3.2'),
  (4, 'Fijar los asientos', 'M2 §4.1'),
  (4, 'Conectar el salpicadero', 'M2 §4.2'),
  (5, 'Montar las ruedas', 'M3 §5.1'),
  (5, 'Llenar el líquido de frenos', 'M3 §5.2')
)
""")
