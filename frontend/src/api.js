const BASE = "/api/videos";

async function handle(res) {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || `HTTP ${res.status}`);
  }
  return res.status === 204 ? null : res.json();
}

export const api = {
  list: () => fetch(BASE).then(handle),
  upload: (files) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return fetch(BASE, { method: "POST", body: form }).then(handle);
  },
  addLink: (url) =>
    fetch(`${BASE}/link`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    }).then(handle),
  retry: (id) => fetch(`${BASE}/${id}/retry`, { method: "POST" }).then(handle),
  remove: (id) => fetch(`${BASE}/${id}`, { method: "DELETE" }).then(handle),
  downloadUrl: (id) => `${BASE}/${id}/download`,
};
