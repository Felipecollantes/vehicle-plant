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
- **An index of the open defects that also has their `id`** (`defect (vehicle_id) include (id)`), so that the summary
  finds the oldest without reading the table. In a trial with JIT on, for eight people and as the middle of five rounds, the summary went from 22.2 to
  18.8 ms just loaded, from 26.4 to 20.7 after cleaning and from 56.9 to 53.8 in the bloated state; without JIT, from
  30.9 to 28.9 there. The gain is small, it did not keep the bloated state under the limit by itself, and it needs a
  migration and 408 kB instead of 296. Its cost when writing was not measured.
- **Writing the summary in other ways:** grouping the defects before joining them, or not sharing one list of vehicles
  between its two parts. Same answer, and not faster.
- **Splitting `audit_log` in parts.** The PostgreSQL guide suggests it when a table exceeds the memory of the server.
  This one does not, and the history already takes 2 ms. To be reviewed if old events have to be deleted.

## The summary of the line

`GET /api/line` reads every unfinished vehicle and every open defect. Measured on 2026-12-30 with a million vehicles
(10,491 unfinished, 2,691 stopped), on a server that is not the one of the tables above and not at the same moment, so
do not compare the numbers with those: PostgreSQL 18.7, `shared_buffers` 128 MB, `work_mem` 4 MB, 10 processors shared
with other work, load between 2 and 5.

**The API does not compile its queries** (`jit = off`, in `src/plant/database.py`; `performance/measure.py` uses the
same setting). PostgreSQL compiles a query when it expects it to be expensive, and the summary crossed that line when
the tables had many dead rows: compiling took 13 to 16 ms of a query that is over in about 20.

The time that 95 of every 100 runs do not exceed, as the middle of five rounds, and the slowest round in parentheses:

| State of the data | 1 | 8 | 1, with JIT | 8, with JIT |
|---|---|---|---|---|
| Just loaded | 13.6 ms (21.6) | 24.5 ms (28.3) | no JIT in its plan | no JIT in its plan |
| Mixed | 15.4 ms (15.4) | 30.3 ms (34.8) | 30.4 ms (36.6) | 58.7 ms (78.7) |
| Bloated, the worst | 15.9 ms (18.2) | 30.3 ms (36.5) | 28.6 ms (34.0) | 61.2 ms (85.7) |

Both of the last two have PostgreSQL's cleaning (autovacuum) switched off:

- **Mixed:** about 213,000 dead rows in `vehicle`, left by timing "Advance a vehicle", which undoes each run; then 5,000
  defects opened and 5,000 resolved, which leaves more than twice as many stopped vehicles.
- **Bloated:** after that, `vehicle` rewritten without dead rows, and then 201,096 changes of vehicles undone.
  `vehicle_unfinished` grows to 6 MB. With the default settings, autovacuum starts at about this many dead rows.

The plans use `vehicle_unfinished` and `defect_open`, and read no whole table.

The other queries, on the data just loaded, in the same run and also without JIT:

| | 1 | 8 |
|---|---|---|
| Stopped vehicles by station | 1.5 ms | 3.5 ms |
| First page of vehicles | 1.6 ms | 4.5 ms |
| First page of stopped vehicles | 1.8 ms | 4.6 ms |
| History of a vehicle | 1.3 ms | 2.3 ms |
| Defects of a vehicle | 0.4 ms | 1.9 ms |
| Advance a vehicle | 0.4 ms | 1.8 ms |

**Is the limit always met?** Not shown. With the final code, none of 44 rounds of the summary with no tests of ours
running went over 50 ms; the highest took 46.5 ms, in the first 30 seconds after loading. In 11 of them we checked that
nobody else was at work on the server: 28.4 at most. With the Python tests running in one process against the same
server, in five rounds, 38.6 at most. In the only round with six copies of the tests at once (paused one by one as it
ran) and a load of 8.7 to 10.7, the summary took **51.0 ms** for eight people, against 21.4 and 21.3 in the quiet rounds
before and after. So a busy computer can take it over the limit.

**The slow runs.** Earlier the same day, on data just loaded and with JIT on, some runs of the summary took 56.2 ms for
one person and 52.1, 59.7 and 69.3 ms for eight. Their plans had no JIT. A busy computer may be the cause, but it is not
proved: there the other queries grew more (stopped vehicles by station up to 19.8 ms and advancing up to 6.1 ms for
eight, against 5.3 and 2.1 with the six copies), and that trial was cut after one round.

`README.md` repeats one run on data just loaded, the summary and the other queries, with the server of
`performance/compose.yaml`. The mixed and bloated states, the rounds, the columns with JIT and the runs with tests were
trials made apart, with scripts that are not in the repository.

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
