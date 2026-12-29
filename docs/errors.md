# Errors of the API

Written by `python -m plant.errors` from `src/plant/errors.py`: do not edit it by hand.

Every error has the same shape, `application/problem+json` ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html)):

- `code`: stable. Use it to choose the message for the person; never read `title` or `detail` for that.
- `type`: the link to its section on this page.
- `title`, `status` and `detail`: what happened and what to do, for developers.
- `request_id`: finds the request in the logs. It is also in the header `X-Request-ID` of every answer.
- `errors`: only in `invalid_request`. The `location`, `field`, `code` and `detail` of each wrong field.

## invalid_request

422. The request is not valid. Correct the fields listed in `errors`.

## malformed_request

400. The request cannot be read. Check its format and its headers.

## not_found

404. This address does not exist. Check the address.

## vehicle_not_found

404. The vehicle does not exist. Load the list of vehicles again.

## defect_not_found

404. The defect does not exist. Load the defects of the vehicle again.

## method_not_allowed

405. This address does not accept this method. See the header `Allow`.

## request_too_large

413. The request is too large. Send less data.

## vehicle_number_key

409. The number already belongs to a vehicle. Use another number.

## vehicle_transition

409. The vehicle cannot go from its status to that one. Load the vehicle again and choose one of its next statuses.

## vehicle_station

409. The vehicle cannot go to that station. Load the vehicle again: no station is skipped.

## vehicle_open_defects

409. The vehicle has open defects. Resolve its open defects before moving it.

## vehicle_pending_steps

409. The station has steps without marking. Mark every step of the station, also after returning from rework.

## step_not_in_station

409. The step is not one of the current station of the vehicle. Load the steps of the vehicle again.

## step_completion_once

409. The step is already marked in this visit to the station. Load the steps of the vehicle again.

## defect_vehicle_closed

409. The vehicle does not accept defects. Put it on hold first. A scrapped one has no way back.

## service_unavailable

503. The service cannot answer now. Wait and try again. Check first whether a change was saved.

## internal_error

500. Something failed on our side. Report the `request_id`.
