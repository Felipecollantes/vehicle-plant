# Architecture

The rules of the plant are in [domain.md](domain.md). This page shows the parts of the system that exist;
[README.md](../README.md) lists what is not built yet.

```mermaid
---
title: Container diagram of the vehicle assembly plant
config:
  flowchart:
    wrappingWidth: 320
---
flowchart TB
    people["<b>People of the plant</b><br/>[Person]<br/>See the vehicles."]
    simulator["<b>Simulator</b><br/>[Test tool: Python]<br/>Takes vehicles through the line,<br/>as a person would"]

    subgraph plant["The product [Software system]"]
        web["<b>Web</b><br/>[Container: React, TypeScript]<br/>Screens for computer and mobile"]
        api["<b>API</b><br/>[Container: Python, FastAPI]<br/>Receives every request and<br/>translates the rejections"]
        database[("<b>Database</b><br/>[Container: PostgreSQL 18]<br/>Keeps the data and<br/>enforces the main rules")]
    end

    people -- "Use, in a browser [HTTP]" --> web
    web -- "Sends requests to [JSON over HTTP]" --> api
    simulator -- "Sends requests to [JSON over HTTP]" --> api
    api -- "Reads and writes as the user app [SQL, psycopg]" --> database

    classDef today fill:#1f6f43,stroke:#0f3d24,color:#ffffff
    class people,database,api,simulator,web today
```

It follows the container diagram of the [C4 model](https://c4model.com/diagrams/container), where a container is an
application or a data store, not a Docker container.

- **Database.** It has the tables, the main rules, the permissions of the user `app` and the indexes. Alembic applies its
  migrations. The tests act as `app`, the user of the API.
- **API.** The only way in for the web and the simulator.
- **Web.** Python serves its files, so there is no second server. It talks only to the API, never to the database.
- **Simulator.** It uses the API without shortcuts, to prove that whole journeys work.

## Decisions

| | Decision |
|---|---|
| 1 | [One application with PostgreSQL](decisions/0001-one-application-with-postgresql.md) |
| 2 | [The database enforces the main rules](decisions/0002-the-database-enforces-the-rules.md) |
| 3 | [SQL with psycopg, without an ORM](decisions/0003-sql-without-an-orm.md) |
| 4 | [One error format, with a fixed code](decisions/0004-one-error-format.md) |
| 5 | [After rework, the steps are marked again](decisions/0005-repeat-the-steps-after-rework.md) |

Each important decision has a short numbered file, an idea of
[Michael Nygard](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions). If one is reversed, its
file stays, marked as replaced, with a link to the new one.
