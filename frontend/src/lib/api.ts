export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

type Params = Record<string, string | number | undefined>;

export function url(path: string, params: Params = {}): string {
  const query = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") query.set(k, String(v));
  const tail = query.toString();
  return `/api${path}${tail ? `?${tail}` : ""}`;
}

async function call<T>(method: string, target: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    const form = body instanceof FormData;
    res = await fetch(target, {
      method,
      signal,
      headers: body === undefined || form ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : form ? body : JSON.stringify(body),
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("Sunucuya ulaşılamıyor. baslat.bat penceresi açık mı?", 0);
  }
  if (!res.ok) {
    const detail = await res.json().then(
      (b) => b.detail,
      () => null,
    );
    throw new ApiError(typeof detail === "string" ? detail : `Beklenmeyen hata (${res.status}).`, res.status);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export const http = {
  get: <T>(target: string, signal?: AbortSignal) => call<T>("GET", target, undefined, signal),
  post: <T>(target: string, body?: unknown) => call<T>("POST", target, body),
  put: <T>(target: string, body: unknown) => call<T>("PUT", target, body),
  del: (target: string) => call<void>("DELETE", target),
};

export const errorText = (e: unknown) => (e instanceof Error ? e.message : "Bilinmeyen hata.");
