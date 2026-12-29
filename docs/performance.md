# Performance with a high load

The limit: 95 of every 100 runs of a screen query take less than 50 ms. `README.md` says how to repeat this.

## The data

One million vehicles over five years, 473,698 defects and 19.9 million rows in `audit_log`: about 2.1 GB with the
indexes of the keys, in a database limited to 2 GB of memory. As in a real plant, 99 of every 100 vehicles are finished
and only about 9,500 are in production. 2,691 vehicles are stopped.

## Before and after the indexes

Measured one after the other on 2026-12-29, with PostgreSQL 18.7 in Docker on an Apple M4 laptop. Each cell is the time
that 95 of every 100 runs do not exceed, for one person and for eight at once. Advancing is timed without saving it.

| | Before, 1 | Before, 8 | After, 1 | After, 8 |
|---|---|---|---|---|
| Stopped vehicles by station | 61 ms | 280 ms | 2.1 ms | 5.0 ms |
| History of a vehicle | 639 ms | 4,604 ms | 1.0 ms | 2.2 ms |
| Defects of a vehicle | 14 ms | 129 ms | 0.6 ms | 2.0 ms |
| Advance a vehicle | 18 ms | 61 ms | 0.6 ms | 2.0 ms |

Before, each one read a whole table to find a few rows. Advancing a vehicle did too: the database looks for its open
defects. The history read 197,376 pages of 8 kB; now it reads 29.

A second measurement after loading the data again gave similar or lower times, except the history: 4.1 ms for one person
and 8.9 ms for eight.

The list of the API came later, so it has no "before". Measured on 2026-12-29 on the first page, which has the
most work because the newest vehicles are the ones in production:

| | 1 | 8 |
|---|---|---|
| First page of vehicles, saying which ones are stopped | 1.6 ms | 3.9 ms |
| First page of stopped vehicles | 1.9 ms | 4.3 ms |

## The four indexes

They take 158 MB. Creating them took 5 seconds.

| Index | Size | Why |
|---|---|---|
| `audit_log_vehicle` | 147 MB | The history of a vehicle |
| `defect_vehicle` | 10 MB | The defects of a vehicle |
| `defect_open` | 296 kB | Only the open defects: with it and the next one, the stopped vehicles are found almost without reading either table |
| `vehicle_unfinished` | 344 kB | Only the vehicles neither ready for sale nor scrapped, 1 of every 100 |

The cost of writing, measured apart with `pgbench` and eight people at once, in the time that 95 of every 100 do not
exceed:

- Adding a row to `audit_log`: from 0.33 to 0.38 ms with its index.
- Advancing a vehicle, noting it in `audit_log` and saving both: from 0.92 to 0.96 ms with `vehicle_unfinished`. Every
  advance now has to write in the indexes of `vehicle`; before, some did not.

After 90,000 advances and before PostgreSQL cleaned up the old rows, the stopped vehicles took 5.9 ms with eight people.

The query of stopped vehicles must say the same as its index and as `docs/domain.md`: neither `scrapped` nor
`ready_for_sale`. The API and `performance/measure.py` share it, in `src/plant/vehicles.py`. If the definition changes,
the three change.

## Discarded

- **An index on `audit_log` that also keeps the order by date.** Five times larger (770 MB) and no faster: a vehicle has
  about 20 events, and sorting them costs nothing.
- **Only the indexes on `defect`.** The stopped vehicles still took about 40 ms, because the whole `vehicle` table was
  read.
- **No `defect_open`.** With the other three, the stopped vehicles took 121 ms with eight people at once.
- **Counting also those ready for sale, which rule 3 leaves without open defects.** 135 ms with eight people. With
  `random_page_cost = 1.1`, 49 ms: too close to the limit.
- **Splitting `audit_log` in parts.** The PostgreSQL guide suggests it when a table exceeds the memory of the server.
  This one does not, and the history already takes 2 ms. To be reviewed if old events have to be deleted.

## The API

Measured on 2026-12-29 with the same million vehicles, one server process and the permissions of `app`. Nobody pauses
between requests, so 100 at once are many more than 100 people looking at their screens. Each cell is the time that 95
of every 100 requests do not exceed, in the worse of two runs.

| | 8 at once | 40 at once | 100 at once |
|---|---|---|---|
| First page of vehicles | 20 ms | 71 ms | 182 ms |
| A page in the middle | 16 ms | 78 ms | 228 ms |
| One vehicle | 12 ms | 59 ms | 166 ms |
| The steps of one in assembly | 15 ms | 81 ms | 231 ms |
| The defects of one that has them | 16 ms | 129 ms | 363 ms |
| Create a vehicle | 18 ms | 88 ms | 267 ms |

No request failed. The times vary with whatever else the computer does: in the other run, the defects took 73 ms with 40
at once and 169 ms with 100.

**The limit.** The API answers between 476 and 886 requests per second, and with more people it does not answer more: each
one waits longer. Its process used 1.2 cores all the time. A second process answered between 8 % and 24 % more with 40 and
100 at once, so it is not the only limit. We have not found the other: the script, the API and PostgreSQL shared the same
computer. To repeat both, read the processor time of the process in `/proc` every eight seconds, and start the API with
`--workers 2`.

## What this does not measure

The network, the disk of a real server, moves through the API, and the queries of the first table with more than eight
people. The invented log does not tell the rework
of a vehicle, and `step_completion` is empty: its index `step_completion_once` and the reading of the steps before each
move are not measured yet. These indexes stop writes while they are created; in a plant already working they would be
created with `concurrently`.

Sources (PostgreSQL 18, read 2026-12-29), under postgresql.org/docs/18/: ddl-constraints.html, indexes-partial.html,
ddl-partitioning.html, populate.html, sql-createindex.html.
