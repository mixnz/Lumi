export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function errorDetail(response: Response, fallback: string): Promise<string> {
  try {
    const data = await response.json();
    return typeof data?.detail === "string" ? data.detail : fallback;
  } catch {
    return fallback;
  }
}

export interface ApiOptions {
  method?: string;
  body?: unknown;
}

/** Calls the Lumi API. A body means POST unless a method is given. Throws ``ApiError`` with the server's reason. */
export async function api<T = unknown>(path: string, options: ApiOptions = {}): Promise<T> {
  const init: RequestInit = { method: options.method ?? (options.body !== undefined ? "POST" : "GET") };
  if (options.body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(options.body);
  }
  const response = await fetch(path, init);
  if (!response.ok) throw new ApiError(await errorDetail(response, "Yêu cầu không thành công."), response.status);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export function errorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiError && error.message ? error.message : fallback;
}
