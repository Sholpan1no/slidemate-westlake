/** JSON POST with the server's error contract ({error: message}) and a timeout. */
export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export async function postJSON(url, body, { headers = {}, timeoutMs = 115000, fetchImpl = globalThis.fetch } = {}) {
  const response = await fetchImpl(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...headers },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(timeoutMs),
  });
  let data = null;
  try { data = await response.json(); } catch { data = null; }
  if (!response.ok) throw new ApiError((data && (data.error || data.message)) || `HTTP ${response.status}`, response.status);
  return data;
}
