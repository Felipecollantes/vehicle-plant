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

## The summary of the line

`GET /api/line` reads every unfinished vehicle and every open defect. Measured on 2026-12-30 with `performance/load.py`
and `performance/measure.py`, which times the statement of the API, on a million vehicles (10,491 unfinished, 2,691
stopped; 2,358 MB). **It did not always stay under the limit.**

The server was not the one of the tables above, and not at the same moment, so do not compare these numbers with those.
It was PostgreSQL 18.7 with `shared_buffers` 128 MB, `work_mem` 4 MB, `effective_cache_size` 4 GB,
`random_page_cost` 4 and `jit` on. Its memory limit was not checked. The computer was shared with other work: its load
was between 4.2 and 9.3, with 10 processors.

Each cell has the lowest and the highest of three runs of the time that 95 of every 100 runs do not exceed:

| | 1 | 8 |
|---|---|---|
| Summary of the line | 12.5 to 26.4 ms | 25.2 to 52.1 ms |
| Stopped vehicles by station | 2.0 to 3.0 ms | 4.8 to 5.8 ms |
| First page of vehicles | 2.0 to 6.2 ms | 6.1 to 10.9 ms |
| First page of stopped vehicles | 2.8 to 5.2 ms | 6.9 to 11.4 ms |
| History of a vehicle | 3.3 to 12.8 ms | 6.8 to 13.7 ms |
| Defects of a vehicle | 0.6 to 2.0 ms | 2.4 to 5.4 ms |
| Advance a vehicle | 0.5 to 1.4 ms | 2.0 to 2.1 ms |

Two earlier runs of the same day, with the same statement and data loaded again, were slower for the summary: 56.2 and
28.2 ms for one person, and 59.7 and 69.3 ms for eight. The load of the computer was not recorded then. Why the runs
differ so much is not known.

The plan uses `vehicle_unfinished` and `defect_open`, and reads no whole table. Most of the time goes in reading the
12,596 open defects from their table, because `defect_open` does not have the `id` that says which is the oldest.
No index was added. Two other ways of writing the statement gave the same answer and were not faster: grouping the
defects before joining them, and not sharing one list of vehicles between the two parts.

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
