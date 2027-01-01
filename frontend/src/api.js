
export const authHeaders = (auth) => (auth.token ? { Authorization: `Bearer ${auth.token}` } : { "X-Admin-Key": auth.key });

export async function request(auth, path, { method = "GET", body } = {}) {
  let res;
  try {
    res = await fetch(auth.url + path, {
      method,
      headers: { ...authHeaders(auth), "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("Cannot reach the server. Check that it is running and the URL is correct.");
  }
  const data = await res.json().catch(() => null);
  if (res.ok) return data;
  let message = data?.detail ?? `HTTP ${res.status}`;
  if (Array.isArray(message)) message = message.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join(", ");
  if (res.status === 429) message += ` (retry in ${res.headers.get("Retry-After")} seconds)`
  const error = new Error(`${res.status}: ${message}`);
  error.status = res.status;
  throw error;
}
