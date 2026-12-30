import type { TFunction } from "i18next";
import type { Problem } from "./api";
import { es } from "./texts/es";

// What the browser throws without a network, and when the limit of time ends: WebKit gives
// the last one if the answer had already started.
const NO_ANSWER = ["TypeError", "TimeoutError", "AbortError"];

function isProblem(
  failure: unknown,
): failure is { code: string; request_id: string } {
  return (
    typeof failure === "object" &&
    failure !== null &&
    "code" in failure &&
    "request_id" in failure
  );
}

/** A web older than the API can receive a `code` that it does not know. */
function isKnown(code: string): code is Problem["code"] {
  return Object.hasOwn(es.errors, code);
}

/** Say to a person why a request failed. */
export function describeFailure(failure: unknown, t: TFunction): string {
  if (failure instanceof Error && NO_ANSWER.includes(failure.name)) {
    return t("failures.noAnswer");
  }
  if (!isProblem(failure)) {
    return t("failures.unknown");
  }
  const { code, request_id: number } = failure;
  if (isKnown(code) && code !== "internal_error") {
    return t(`errors.${code}`);
  }
  // Only these are worth reporting: the number finds the request in the logs.
  const text = isKnown(code) ? t(`errors.${code}`) : t("failures.unknown");
  return `${text} ${t("failures.report", { number })}`;
}
