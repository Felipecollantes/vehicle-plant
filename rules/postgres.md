# PostgreSQL 18.7 + Alembic 1.20 (migrations/)

Commands: `pytest`, inside check; its tests apply the migrations to a real database.
Sources (PostgreSQL 18, read 2026-12-29), under postgresql.org/docs/18/: transaction-iso.html,
ddl-priv.html, runtime-config-client.html, database-roles.html, app-pgdump.html.

## Check already rejects
A migration that does not apply or does not go back; a table nobody agreed; a permission of
`app` that is missing or left over; a guard that lets a forbidden change pass.

## Rules
- Write the SQL by hand in the next numbered file, because autogenerate does not see
  triggers or permissions. Once a migration is in `main`, add another instead of editing it:
  the databases that already applied it would never get the change.
- Name the constraint in every `raise exception`, because the API uses that name as the
  error `code`. Bad: `raise exception 'open defects'`
  Good: `... using errcode = 'check_violation', constraint = 'vehicle_open_defects'`
- Write the schema of every table inside a function, because a temporary table with the same
  name is found first. Bad: `from defect` Good: `from public.defect`
- When a rule reads another table, make the other side write the row they share. A lock
  alone does not stop a `repeatable read` transaction, which keeps reading its old data.
  Bad: `select ... for share` Good: `update public.vehicle set status = status ...`
- Guard `update` as well as `insert`, because `app` can reach the same forbidden state
  by changing a row that already exists.
- Create a role only if it is missing and do not drop it in the downgrade: all the
  databases of the server share it. Never write its password.
- Grant table by table and verb by verb, and `update` by column: the rest must not change.
  Bad: `grant update on defect` Good: `grant update (status) on defect`

## Mistakes we already made
- 2026-12-29: with `for share`, a `repeatable read` transaction advanced a vehicle with an
  open defect → opening a defect writes the vehicle.
- 2026-12-29: any user can create temporary tables by default, and one called `defect` hid
  the real one → `revoke temporary`, and the schema in every function. Both, because
  `pg_dump` without `--create` does not keep the permissions of the database.
