# 3. SQL with psycopg, without an ORM

Status: accepted, 2026-12-29. The migrations, the tests and the measurements already work like this; the API is planned.

## What forces the decision

The API needs a way to talk to PostgreSQL. The rules, permissions and indexes are already written in SQL
([decision 2](0002-the-database-enforces-the-rules.md)), and the speed depends on the exact query
([performance.md](../performance.md)).

## Options

- **Do nothing more.** Keep psycopg, the driver that the project already uses, and write the SQL.
- **An ORM**, such as SQLAlchemy. It writes the repeated queries and turns rows into objects. It also adds a second
  description of the tables, and we would still write the triggers and permissions in SQL.

## Decision

SQL by hand with psycopg. In the API, values will travel as parameters, never inside the text of the query. The types of
psycopg ask for [literal text](https://www.psycopg.org/psycopg3/docs/advanced/typing.html). That page says that no tool
checked it when it was written; `ty` 1.5.0, which is part of `check`, does: it rejects a query joined with variable text.
There is one way past it: a query turned into bytes with `.encode()`. No tool stops that one; review does.

Alembic only numbers and applies the migrations, whose SQL is also written by hand ([postgres.md](../../rules/postgres.md)
says why). SQLAlchemy is installed because Alembic needs it. Only `migrations/env.py` uses it, to open the connection.

## What we lose

- Simple queries are repeated, and each new column is added by hand to every query that needs it.
- The types do not check the names of tables and columns: only running the query finds that mistake.
- Changing to another database means rewriting the queries.

## How to undo it

Add an ORM for one topic and move its queries little by little: both can use the same tables. The migrations stay.

## What would change it

Most queries of the API being the same create, read, update and delete with another table name. We will count them when
several screens exist.
