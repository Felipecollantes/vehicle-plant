# Performance with a high load

The limit: 95 of every 100 runs of a screen query take less than 50 ms. `README.md` says how to repeat this.

## The data

One million vehicles over five years, 473,698 defects and 19.9 million rows in `audit_log`: about 2.1 GB with the
indexes of the keys, in a database limited to 2 GB of memory. As in a real plant, 98 of every 100 vehicles are finished
and only about 9,500 are in production. 2,691 vehicles are stopped.

## Before and after the indexes

Measured one after the other on 2026-12-29, with PostgreSQL 18.7 in Docker on an Apple M4 laptop. Each cell is the time
that 95 of every 100 runs do not exceed, for one person and for eight at once.

| | Before, 1 | Before, 8 | After, 1 | After, 8 |
|---|---|---|---|---|
| Stopped vehicles by station | 61 ms | 280 ms | 2.1 ms | 5.0 ms |
| History of a vehicle | 639 ms | 4,604 ms | 1.0 ms | 2.2 ms |
| Defects of a vehicle | 14 ms | 129 ms | 0.6 ms | 2.0 ms |
| Advance a vehicle | 18 ms | 61 ms | 0.6 ms | 2.0 ms |

Before, each one read a whole table to find a few rows. Advancing a vehicle did too: the database looks for its open
defects. The history read 197,376 pages of 8 kB; now it reads 29.

## The four indexes

They take 158 MB. Creating them took 5 seconds.

| Index | Size | Why |
|---|---|---|
| `audit_log_vehicle` | 147 MB | The history of a vehicle |
| `defect_vehicle` | 10 MB | The defects of a vehicle |
| `defect_open` | 296 kB | Only the open defects: with it and the next one, the stopped vehicles are found without reading either table |
| `vehicle_unfinished` | 344 kB | Only the vehicles neither ready for sale nor scrapped, 1 of every 100 |

The cost of writing: with eight people adding rows to `audit_log` at once, the time that 95 of every 100 do not exceed
went from 0.33 to 0.38 ms with its index.

The query of stopped vehicles leaves out those ready for sale. It is safe because rule 3 of `docs/domain.md` leaves no
open defect on them. If that rule changes, this query and its index must change too.

## Discarded

- **An index on `audit_log` that also keeps the order by date.** Five times larger (770 MB) and no faster: a vehicle has
  about 20 events, and sorting them costs nothing.
- **Only the indexes on `defect`.** The stopped vehicles still took about 40 ms, because the whole `vehicle` table was
  read.
- **No `defect_open`.** With the other three, the stopped vehicles took 121 ms with eight people at once.
- **Splitting `audit_log` in parts.** The PostgreSQL guide suggests it when a table exceeds the memory of the server.
  This one does not, and the history already takes 2 ms. To be reviewed if old events have to be deleted.

## What this does not measure

The API, the network, and more than eight people. The invented log does not tell the rework of a vehicle, and
`step_completion` is empty: its indexes will come with the queries that need them. These indexes stop writes while they
are created; in a plant already working they would be created with `concurrently`.

Sources (PostgreSQL 18, read 2026-12-29), under postgresql.org/docs/18/: ddl-constraints.html, indexes-partial.html,
ddl-partitioning.html, populate.html, sql-createindex.html.
