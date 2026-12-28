export async function request(auth, path, { method = "GET", body } = {}) {
  let res;
  try {
    res = await fetch(auth.url + path, {
      method,
      headers: { "X-Admin-Key": auth.key, "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("Backend tak nahi pohanch sake. Server aur URL check karo.");
  }
  const data = await res.json().catch(() => null);
  if (res.ok) return data;
  let message = data?.detail ?? `HTTP ${res.status}`;
  if (Array.isArray(message)) message = message.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join(", ");
  if (res.status === 429) message += ` (${res.headers.get("Retry-After")} seconds baad)`;
  const error = new Error(`${res.status}: ${message}`);
  error.status = res.status;
  throw error;
}