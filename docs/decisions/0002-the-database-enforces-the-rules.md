# 2. The database enforces the main rules

Status: accepted, 2026-12-29. The rules in the database exist, except rule 7 of
[domain.md](../domain.md), and the API translates the
ones that its routes can break.

## What forces the decision

Two people act at once: one opens a defect while the other advances the vehicle. If each program checks first and writes
later, both checks can pass and a vehicle advances with an open defect.

## Options

- **Do nothing.** Write the rules in a document and trust every program.
- **Check in the API.** The rules are in Python, easier to read and to test. The API then has to lock the right rows
  every time, and any other program that connects can skip the rules.
- **Check in the database.** Every program that connects as `app` obeys them.

## Decision

Constraints reject invalid data; triggers decide how a vehicle moves and when it accepts a defect. Triggers are needed
because PostgreSQL does not support a `check` constraint that
[reads other rows](https://www.postgresql.org/docs/18/ddl-constraints.html). Each rejection of a trigger carries the name
of its rule. The API translates that name into an answer ([decision 4](0004-one-error-format.md)) and does not check
the same rule again.

Not every rule is in the database. [domain.md](../domain.md) says who enforces each one, which test proves it and which
are pending; some belong to the API.

## What we lose

- The rules depend on PostgreSQL, and a trigger is harder to follow than Python.
- Changing a rule needs a migration.
- The rules that belong to the API do not protect the data from another program that connects as `app`.
- An administrator of the database can switch the triggers off.

## How to undo it

Write the rules in the API, with the same tests acting through it, and then remove the triggers in a new migration. The
two sides must not decide the same rule for long.

## What would change it

- Advancing a vehicle over the limit of [performance.md](../performance.md) because of the triggers. In that
  measurement it takes 2.0 ms with eight people at once, and the limit is 50 ms.
- A main rule that needs data from outside this database.
