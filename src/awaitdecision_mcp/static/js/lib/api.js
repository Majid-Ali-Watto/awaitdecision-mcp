// The client for the app's REST API under /api.

export async function api(path, { method = 'GET', body, signal } = {}) {
  // A Blob (an image file) is sent as it is; anything else as JSON.
  const raw = body instanceof Blob;
  const res = await fetch(`/api${path}`, {
    method,
    signal,
    headers: body ? { 'Content-Type': raw ? body.type : 'application/json' } : {},
    body: body ? (raw ? body : JSON.stringify(body)) : undefined,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const d = data?.detail;
    const msg = typeof d === 'string' ? d
      : Array.isArray(d) ? d.map((e) => `${e.loc.slice(1).join('.') || 'body'}: ${e.msg}`).join('; ')
      : `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}
