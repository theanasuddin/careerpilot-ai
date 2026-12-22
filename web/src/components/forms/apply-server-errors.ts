import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { ApiError } from "@/lib/api/errors";

/**
 * Show the API's field errors next to the matching inputs. A path such as "job_titles.2"
 * goes on the job_titles field. Returns a message for the form footer.
 */
export function applyServerErrors<T extends FieldValues>(
  error: unknown,
  fieldNames: readonly Path<T>[],
  setError: UseFormSetError<T>,
): string {
  if (!(error instanceof ApiError)) return "Something went wrong. Try again.";

  let matched = 0;
  for (const [path, message] of Object.entries(error.fields)) {
    const name = fieldNames.find((field) => path === field || path.startsWith(`${field}.`));
    if (name) {
      setError(name, { type: "server", message });
      matched += 1;
    }
  }
  if (matched > 0) return "Some fields need fixing.";
  return error.message;
}
