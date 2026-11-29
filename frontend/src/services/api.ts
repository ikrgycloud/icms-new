export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly requestId?: string) {
    super(message);
    this.name = 'ApiError';
  }
}

let accessToken: string | undefined;

export const setAccessToken = (token?: string) => { accessToken = token; };

type RequestOptions = { method?: string; body?: unknown; grant?: string; signal?: AbortSignal };

async function request(
  path: string,
  options: RequestOptions,
  accept: string,
): Promise<Response> {
  const headers = new Headers({ Accept: accept });
  if (options.body !== undefined) headers.set('Content-Type', 'application/json');
  if (options.grant) headers.set('X-ICMS-Grant', options.grant);
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`);
  const response = await fetch(`/api/v1${path}`, {
    method: options.method ?? 'GET',
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    headers,
    credentials: 'same-origin',
    cache: 'no-store',
    signal: options.signal,
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new ApiError(response.status, detail.error?.message ?? 'The service could not complete this request.',
      detail.error?.request_id);
  }
  return response;
}

export async function api<T = void>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await request(path, options, 'application/json');
  return response.status === 204 ? undefined as T : response.json();
}

export async function downloadCsv(path: string, grant?: string): Promise<Blob> {
  return (await request(path, { method: 'POST', grant }, 'text/csv')).blob();
}

export function params(options: Record<string, string | number | boolean | undefined | null>) {
  const values = Object.entries(options).filter(([, value]) => value !== undefined && value !== null && value !== '');
  return values.length ? `?${new URLSearchParams(values.map(([key, value]) => [key, String(value)]))}` : '';
}

export function explain(error: unknown) {
  return error instanceof Error ? error.message : 'The request failed. Please try again.';
}
