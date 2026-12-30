import type { Problem, Vehicle } from "../api";

export const es = {
  plant: "Planta de vehículos",
  skip: "Saltar al contenido",
  screens: "Pantallas",
  language: "Idioma",
  vehicles: {
    title: "Vehículos",
    filter: "Filtrar vehículos",
    all: "Todos",
    onlyStopped: "Parados",
    loading: "Cargando vehículos…",
    dataFrom: "Datos de las {{time, datetime(hour: 2-digit; minute: 2-digit)}}",
    updating:
      "Datos de las {{time, datetime(hour: 2-digit; minute: 2-digit)}}. Actualizando…",
    update: "Actualizar",
    retry: "Reintentar",
    notUpdated: "No se han podido actualizar los datos.",
    empty: "Todavía no hay vehículos",
    noneStopped: "Ningún vehículo parado",
    noMore: "No hay más vehículos",
    noMoreStopped: "No hay más vehículos parados",
    number: "Número",
    model: "Modelo",
    place: "Lugar",
    inStation: "{{status}}, estación {{station}}",
    stopped: "Parado",
    next: "Siguientes",
    // One for each status of the contract: one missing, or one too many, does not compile.
    statuses: {
      planned: "Planificado",
      in_assembly: "En montaje",
      in_testing: "En banco",
      in_inspection: "En calidad",
      released: "Liberado",
      ready_for_sale: "Listo para venta",
      in_rework: "En reproceso",
      on_hold: "Retenido",
      scrapped: "Baja",
    } satisfies Record<Vehicle["status"], string>,
  },
  monitor: { title: "Monitor de la línea" },
  soon: "Esta pantalla todavía no tiene datos.",
  notFound: {
    title: "Esta página no existe",
    help: "Comprueba la dirección o elige una pantalla arriba.",
  },
  broken: {
    title: "Esta pantalla ha fallado",
    help: "El resto de la aplicación sigue funcionando.",
    reload: "Recargar",
  },
  // One for each `code` of the contract, with the same guard as the statuses.
  errors: {
    invalid_request:
      "Algo de lo que has pedido no es válido. Revisa la dirección o los datos.",
    malformed_request:
      "La planta no entiende lo que ha recibido. Recarga la página.",
    not_found: "Eso no existe en la planta. Recarga la página.",
    vehicle_not_found: "Ese vehículo no existe. Vuelve a cargar la lista.",
    defect_not_found:
      "Ese defecto no existe. Vuelve a cargar los del vehículo.",
    method_not_allowed: "La planta no admite esa acción. Recarga la página.",
    request_too_large: "Has enviado demasiados datos. Envía menos.",
    vehicle_number_key: "Ese número ya es de otro vehículo. Usa otro.",
    vehicle_transition:
      "El vehículo no puede pasar a ese estado. Vuelve a cargarlo.",
    vehicle_station:
      "El vehículo no puede ir a esa estación. Vuelve a cargarlo.",
    vehicle_open_defects:
      "El vehículo tiene defectos abiertos. Resuélvelos antes de moverlo.",
    vehicle_pending_steps:
      "Quedan pasos sin marcar en esta estación. Márcalos antes de moverlo.",
    step_not_in_station:
      "Ese paso no es de la estación del vehículo. Vuelve a cargar los pasos.",
    step_completion_once:
      "Ese paso ya está marcado. Vuelve a cargar los pasos.",
    defect_vehicle_closed:
      "El vehículo no admite defectos. Retenlo antes; si es baja, ya no se puede.",
    service_unavailable:
      "La planta no responde ahora. Espera un momento y vuelve a intentarlo.",
    internal_error: "Algo ha fallado en la planta.",
  } satisfies Record<Problem["code"], string>,
  failures: {
    noAnswer: "No se puede conectar con la planta.",
    unknown: "Ha ocurrido un error inesperado.",
    report: "Si avisas, da este número: {{number}}",
  },
};
