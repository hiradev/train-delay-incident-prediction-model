/* Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod. */
// Thin wrapper around fetch: JSON in, JSON out, readable error messages.
export async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(body.detail)
      ? body.detail.map((d) => `${(d.loc || []).slice(-1)[0]}: ${d.msg}`).join("; ")
      : body.detail || res.statusText;
    const err = new Error(detail); err.status = res.status; throw err;
  }
  return body;
}
