# Architecture

The rules of the plant are in [domain.md](domain.md). This page shows the parts of the system, and which ones exist.

**Today the database exists, and the first part of the API: create vehicles, mark their
steps, move them, keep their defects and summarise the line. The simulator uses it, and so does the web to list the vehicles; the screen of the monitor is not built yet.** Everything with a dashed border is planned. The agent that will investigate problems,
with its own user `worker`, is not drawn yet: rule 7 of [domain.md](domain.md) already limits it.

```mermaid
---
title: Container diagram of the vehicle assembly plant
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
    people["<b>People of the plant</b><br/>[Person]<br/>See the vehicles.<br/>Planned: mark steps, report<br/>defects and release"]
    simulator["<b>Simulator</b><br/>[Test tool: Python]<br/>Takes vehicles through the line,<br/>as a person would"]

    subgraph plant["The product [Software system]"]
        web["<b>Web</b><br/>[Container: React, TypeScript]<br/>Screens for computer and mobile"]
        api["<b>API</b><br/>[Container: Python, FastAPI]<br/>Receives every request and<br/>translates the rejections"]
        database[("<b>Database</b><br/>[Container: PostgreSQL 18]<br/>Keeps the data and<br/>enforces the main rules")]
    end

    subgraph key["Key"]
        exists["Exists today"]
        planned["Planned"]
    end

    people -- "Use, in a browser [HTTP]" --> web
    web -- "Sends requests to [JSON over HTTP]" --> api
    simulator -- "Sends requests to [JSON over HTTP]" --> api
    api -- "Reads and writes as the user app [SQL, psycopg]" --> database

    classDef today fill:#1f6f43,stroke:#0f3d24,color:#ffffff
    classDef later fill:#ffffff,stroke:#555555,color:#222222,stroke-dasharray:6 4
    class people,database,api,simulator,web,exists today
    class planned later
```

It follows the container diagram of the [C4 model](https://c4model.com/diagrams/container), where a container is an
application or a data store, not a Docker container.

- **Database.** It has the tables, the main rules, the permissions of the user `app` and the indexes. Alembic applies its
  migrations. The tests act as `app`, the user of the API.
- **API.** The only way in for the web and the simulator. It still has to add the rules that `domain.md` assigns to it.
- **Web.** Python serves its files, so there is no second server. It talks only to the API, never to the database.
- **Simulator.** It uses the API without shortcuts, to prove that whole journeys work.

## Decisions

| | Decision | Is it built? |
|---|---|---|
| 1 | [One application with PostgreSQL](decisions/0001-one-application-with-postgresql.md) | The database and the first part of the API |
| 2 | [The database enforces the main rules](decisions/0002-the-database-enforces-the-rules.md) | Yes, except rule 7 |
| 3 | [SQL with psycopg, without an ORM](decisions/0003-sql-without-an-orm.md) | Yes |
| 4 | [One error format, with a fixed code](decisions/0004-one-error-format.md) | Yes |
| 5 | [After rework, the steps are marked again](decisions/0005-repeat-the-steps-after-rework.md) | Yes |

Each important decision has a short numbered file, an idea of
[Michael Nygard](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions). If one is reversed, its
file stays, marked as replaced, with a link to the new one.
