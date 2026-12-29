# The rules of the plant

```
planned -> in_assembly (1 to 5) -> in_testing -> in_inspection -> released -> ready_for_sale
                |                      |              |              |             |
                +----------------------+--------------+              +-------------+
                                       v                                    v
                   scrapped <----- in_rework <-------------------------- on_hold -> in_inspection
                                       |
                                       +--> in_assembly (the same station or an earlier one)
```

The tests are in `tests/test_database.py` and, for the API, in `tests/test_journey.py` and `tests/test_defects.py`. **Pending** means that nothing enforces the rule yet.

| Rule | Who enforces it | Test that proves it |
|---|---|---|
| 1. No vehicle advances, is released or is sold with an open defect | Database: `vehicle_open_defects` | `test_open_defect_stops_the_vehicle`, `test_open_defect_stops_the_vehicle_between_stations`, `test_released_vehicle_with_open_defect_is_not_sold`, `test_one_open_defect_among_resolved_ones_stops_the_vehicle` |
| ... also when two people act at once | Database: `guard_defect` writes the vehicle | `test_advance_waits_for_the_defect_being_opened_and_is_rejected`, `test_advance_with_an_old_view_of_the_data_is_rejected` |
| ... and a defect cannot be moved to another vehicle | Database: `defect_vehicle_fixed` | `test_defect_does_not_move_to_another_vehicle` |
| 2. No status is skipped | Database: `vehicle_initial_state`, `vehicle_transition` | `test_vehicle_starts_planned_at_station_0`, `test_forbidden_transition` |
| ... and no station is skipped | Database: `vehicle_station`, `vehicle_transition` | `test_no_station_is_skipped`, `test_rework_does_not_go_forward`, `test_station_does_not_change_outside_assembly` |
| 3. No defect is opened on a vehicle that is `released` or `ready_for_sale`: put it on hold first. Nor on a `scrapped` one, which has no way back | Database: `defect_vehicle_closed` | `test_no_defect_is_opened_on_a_closed_vehicle`, `test_no_defect_is_reopened_on_a_closed_vehicle`, `test_defect_waits_for_the_release_in_progress_and_is_rejected` |
| 4. To leave a station, except to rework, every step of the station is marked | API: `vehicle_pending_steps` | `test_no_station_is_left_with_a_step_pending` |
| ... also after rework: only the marks of this visit to the station count | Database numbers the visits; API | `test_each_entry_to_a_station_is_another_visit`, `test_after_rework_the_steps_are_marked_again` |
| ... and each step is marked once in each visit, only in its station | Database: `step_completion_once`; API: `step_not_in_station` | `test_a_step_is_marked_once_in_each_visit`, `test_only_the_steps_of_its_station_are_marked`, `test_a_mark_waits_for_the_move_in_progress` |
| 5. Only quality releases, and only with the bench test passed | API | **Pending**: quality in step 1e (R4), bench test in step 2a (R6) |
| 6. A resolved defect is not reopened: open another one | API: no route does it. The database only stops it on the closed vehicles of rule 3 | `test_a_resolved_defect_is_not_opened_again` |
| 7. The agent never changes the status of a vehicle | Database: the user `worker` cannot | **Pending**: step 2a, when `worker` is created |

## What a vehicle with an open defect can still do

| It can | Test that proves it |
|---|---|
| Go to rework from `in_assembly`, `in_testing`, `in_inspection` or `on_hold` | `test_open_defect_allows_rework_and_scrap` |
| Be scrapped, from `in_rework` | `test_open_defect_allows_rework_and_scrap` |
| Be put on hold from `released` or `ready_for_sale`. Rule 3 prevents this case; if it ever existed, hold is the way out | `test_open_defect_allows_hold` |

Nothing else. To leave `planned`, or to go from rework back to assembly, resolve the defect first. A defect of another vehicle does not matter: `test_defect_of_another_vehicle_does_not_stop_this_one`.

## Visits

A vehicle starts a new **visit** each time it enters a station, also when it returns from rework to one where it had been. The old marks stay as history and do not count.

## Stopped vehicles

A vehicle is **stopped** when it has at least one open defect and is neither `scrapped` nor `ready_for_sale`. Rule 3 allows no open defect on one that is ready for sale; if it ever existed, it would be a broken rule, not a stopped vehicle. A vehicle on hold without open defects is not stopped: `test_stopped_vehicles_are_counted_once_and_without_the_scrapped`.

## What the application can do

The user `app` owns none of these tables and cannot create others: `test_app_owns_nothing_and_has_no_special_powers`, `test_app_is_denied`. Its permissions are exactly these: `test_app_has_exactly_the_agreed_permissions`.

| Table | `app` can |
|---|---|
| `vehicle` | select; insert `number`, `model` and `manual_version`; update `status` and `station` |
| `defect` | select; insert everything except `id` and `status`; update `component`, `kind`, `severity`, `photo` and `status`, never the original words |
| `audit_log`, `step_completion` | select; insert everything except `id`, the date and the visit, which the database sets |
| `step` | select |
