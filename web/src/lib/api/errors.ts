export const NETWORK_ERROR_MESSAGE =
  "We couldn't reach CareerPilot. Check your connection and try again.";
const FALLBACK_MESSAGE = "Something went wrong on our side. Try again in a minute.";

/** An error from the CareerPilot API, or from failing to reach it (status 0). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  /** Field path, such as "timezone" or "job_titles.2", mapped to what's wrong with it. */
  readonly fields: Record<string, string>;

  constructor(status: number, code: string, message: string, fields: Record<string, string> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

/** What to show when a request failed. */
export function messageOf(error: unknown): string | undefined {
  if (!error) return undefined;
  return error instanceof ApiError ? error.message : "Something went wrong. Try again.";
}

type ErrorPayload = {
  error?: {
    code?: unknown;
    message?: unknown;
    fields?: unknown;
  };
};

function readFields(raw: unknown): Record<string, string> {
  if (!Array.isArray(raw)) return {};
  const fields: Record<string, string> = {};
  for (const item of raw) {
    if (item && typeof item === "object" && "path" in item && "message" in item) {
      const { path, message } = item as { path: unknown; message: unknown };
      if (typeof path === "string" && typeof message === "string" && !(path in fields)) {
        fields[path] = message;
      }
    }
  }
  return fields;
}

export function toApiError(status: number, body: unknown): ApiError {
  const payload = (body && typeof body === "object" ? body : {}) as ErrorPayload;
  const code = typeof payload.error?.code === "string" ? payload.error.code : "http_error";
  const message =
    typeof payload.error?.message === "string" ? payload.error.message : FALLBACK_MESSAGE;
  return new ApiError(status, code, message, readFields(payload.error?.fields));
}

export type FetchResult<T> = { data?: T; error?: unknown; response: Response };

/** Await an openapi-fetch call and return its data, or throw an ApiError. */
export async function call<T>(request: Promise<FetchResult<T>>): Promise<T> {
  let result: FetchResult<T>;
  try {
    result = await request;
  } catch {
    throw new ApiError(0, "network", NETWORK_ERROR_MESSAGE);
  }
  const empty = result.data === undefined && result.response.status !== 204;
  if (!result.response.ok || empty) throw toApiError(result.response.status, result.error);
  return result.data as T;
}
