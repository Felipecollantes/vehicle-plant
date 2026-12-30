import type { es } from "./es";

export const en: typeof es = {
  plant: "Vehicle plant",
  skip: "Skip to content",
  screens: "Screens",
  language: "Language",
  vehicles: {
    title: "Vehicles",
    filter: "Filter vehicles",
    all: "All",
    onlyStopped: "Stopped",
    loading: "Loading vehicles…",
    dataFrom: "Data from {{time, datetime(hour: 2-digit; minute: 2-digit)}}",
    updating:
      "Data from {{time, datetime(hour: 2-digit; minute: 2-digit)}}. Updating…",
    update: "Update",
    retry: "Try again",
    notUpdated: "The data could not be updated.",
    empty: "There are no vehicles yet",
    noneStopped: "No vehicle is stopped",
    noMore: "No more vehicles",
    noMoreStopped: "No more stopped vehicles",
    number: "Number",
    model: "Model",
    place: "Place",
    inStation: "{{status}}, station {{station}}",
    stopped: "Stopped",
    next: "Next",
    statuses: {
      planned: "Planned",
      in_assembly: "In assembly",
      in_testing: "In testing",
      in_inspection: "In inspection",
      released: "Released",
      ready_for_sale: "Ready for sale",
      in_rework: "In rework",
      on_hold: "On hold",
      scrapped: "Scrapped",
    },
  },
  monitor: { title: "Line monitor" },
  soon: "This screen has no data yet.",
  notFound: {
    title: "This page does not exist",
    help: "Check the address or choose a screen above.",
  },
  broken: {
    title: "This screen has failed",
    help: "The rest of the application still works.",
    reload: "Reload",
  },
  errors: {
    invalid_request:
      "Something you asked for is not valid. Check the address or the data.",
    malformed_request:
      "The plant does not understand what it received. Reload the page.",
    not_found: "That does not exist in the plant. Reload the page.",
    vehicle_not_found: "That vehicle does not exist. Load the list again.",
    defect_not_found:
      "That defect does not exist. Load those of the vehicle again.",
    method_not_allowed:
      "The plant does not allow that action. Reload the page.",
    request_too_large: "You have sent too much data. Send less.",
    vehicle_number_key:
      "That number already belongs to another vehicle. Use a different one.",
    vehicle_transition: "The vehicle cannot go to that status. Load it again.",
    vehicle_station: "The vehicle cannot go to that station. Load it again.",
    vehicle_open_defects:
      "The vehicle has open defects. Resolve them before moving it.",
    vehicle_pending_steps:
      "This station has unmarked steps. Mark them before moving it.",
    step_not_in_station:
      "That step is not of the station of the vehicle. Load the steps again.",
    step_completion_once: "That step is already marked. Load the steps again.",
    defect_vehicle_closed:
      "The vehicle does not accept defects. Put it on hold first; if it is scrapped, it is no longer possible.",
    service_unavailable:
      "The plant is not answering now. Wait a moment and try again.",
    internal_error: "Something has failed in the plant.",
  },
  failures: {
    noAnswer: "Cannot connect to the plant.",
    unknown: "An unexpected error has happened.",
    report: "If you report it, give this number: {{number}}",
  },
};
