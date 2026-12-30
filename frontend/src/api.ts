export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Calls the server. Throws ApiError with the server's own explanation, or status 0 if it can't be reached. */
export async function api(path: string, body?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api/${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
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
