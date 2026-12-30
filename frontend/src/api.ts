export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Like fetch, but throws ApiError with the server's own explanation, or status 0 if it can't be reached. */
export async function checkedFetch(
  input: RequestInfo | URL,
  init?: RequestInit,
): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(input, init);
  } catch (reason) {
    if (init?.signal?.aborted) throw reason;
    throw new ApiError(0, "The server can't be reached. Is it running?");
  }
  if (response.ok) return response;
  const detail = await response.json().then(
    (data) => data.detail,
    () => undefined,
  );
  throw new ApiError(
    response.status,
    typeof detail === "string" && detail ? detail : `Server error ${response.status}`,
  );
}

/** Sends the body as JSON. The method is POST when there is a body, unless given. */
export function api(path: string, body?: unknown, method?: string): Promise<Response> {
  if (body === undefined) return checkedFetch(`/api/${path}`, { method: method ?? "GET" });
  return checkedFetch(`/api/${path}`, {
    method: method ?? "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function read<T>(path: string): Promise<T> {
  return (await api(path)).json();
}
