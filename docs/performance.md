# Performance with a high load

The limit: 95 of every 100 runs of a screen query take less than 50 ms. `README.md` says how to repeat this.

## The data

One million vehicles over five years, 473,698 defects and 19.9 million rows in `audit_log`: about 2.1 GB with
indexes, in a database limited to 2 GB of memory. As in a real plant, 98 of every 100 vehicles are finished and only
about 9,500 are in production. 2,691 vehicles are stopped.

## Before: only the indexes of the keys

Measured on 2026-12-29 with PostgreSQL 18.7 in Docker, on an Apple M4 laptop with other applications open. One
query at a time.

| Query | Median | 95 of every 100 | Limit of 50 ms |
|---|---|---|---|
| Stopped vehicles by station | 37 ms | 74 ms | No |
| History of a vehicle | 488 ms | 1,702 ms | No |
| Defects of a vehicle | 16 ms | 26 ms | Yes |

The three read a whole table to find a few rows, each with three processes. The history reads the 19.9 million rows of
`audit_log` to return 20. The defects of a vehicle meet the limit only because nobody else is asking: this is also
the question the database asks each time a vehicle advances.

## What this does not measure

Several people at once, the API and the network. The invented log does not tell the rework of a vehicle, and
`step_completion` is empty.
