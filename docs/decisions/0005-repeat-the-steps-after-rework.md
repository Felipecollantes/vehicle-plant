# 5. After rework, the steps are marked again

Status: accepted, 2026-12-29. Built in the migration `0006_visits.py` and in `src/plant/journey.py`.

## What forces the decision

A vehicle returns from rework to the same station or to an earlier one. Its steps were already marked the first time, but
the repair may have undone that work. If the old marks count, the vehicle crosses those stations without anybody looking.

## Options

- **Do nothing.** The old marks count. It is faster, and it hides work that was undone.
- **Choose which steps to repeat.** Less work, but somebody has to decide each time, and that decision can be wrong.
- **Repeat them all**, in every station the vehicle goes through again.

## Decision

Repeat them all. The old marks stay as history, but do not count to advance. The API enforces it.

The table `step_completion` already allows the same step to be marked more than once for a vehicle, and `app` cannot
change or delete a mark. The database gives each entry to a station a number, the visit, and copies it into each mark. Comparing dates
with `audit_log` would save that column, but the rule would depend on two times never being equal.

## What we lose

- Time: steps that the repair did not touch are repeated too.
- People may mark without looking when they believe that a step is still right.

## How to undo it

Change the check in the API so that the old marks count again. No mark is lost, because all of them are kept.

## What would change it

With real use, two numbers: how often a repeated step finds a new defect, and how much time the repetitions take. If they
find almost nothing and cost a lot, the next option is to repeat only the steps related to the repair.
