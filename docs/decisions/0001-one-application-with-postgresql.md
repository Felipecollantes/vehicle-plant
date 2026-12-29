# 1. One application with PostgreSQL

Status: accepted, 2026-12-29. The database exists; the application is planned.

## What forces the decision

People will need screens and an API on top of the database. We have to choose how many programs to run and how many
places keep data. Very few people maintain everything, and the main rule crosses topics: a defect stops a vehicle.

## Options

- **Do nothing.** Keep only the database, used with SQL. Operators cannot work like that.
- **Microservices**, for example one for vehicles and another for defects. Each can be deployed alone, but the main rule
  would need two services to agree through the network.
- **One application and one database.** The code is divided by topic; one transaction covers a vehicle and its defects.

## Decision

One Python application, divided by topic, with one PostgreSQL. If some work is too slow for a request, a second process
of the same code will do it, not another service.

Martin Fowler recommends [starting with a monolith](https://martinfowler.com/bliki/MonolithFirst.html), because good
boundaries between services are hard to know at the beginning. He also warns that the evidence is limited. Dan McKinley
argues for [boring technology](https://mcfunley.com/choose-boring-technology), and names PostgreSQL and Python, because
the ways they fail are well known.

## What we lose

- Every change deploys the whole application, and a serious failure can stop all of it.
- Nothing physical separates the topics: only discipline and review keep them apart.

## How to undo it

Take one topic out and give it its own tables. It is cheap only while the topics stay separate, and the rules that cross
them would have to be designed again. This is probably the most expensive of these decisions to undo.

## What would change it

- Releases of one team that have to wait for another team.
- A screen query over the limit of [performance.md](../performance.md) after reviewing its indexes. That would first
  change how the data is stored or read, not the number of services.
