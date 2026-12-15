/* Google Drive from the browser (Google Identity Services + Drive REST v3).
 *
 * Scope: drive.file — the app only sees the files and the "ChordBinder" folder
 * it created itself, never the rest of the user's Drive. The access token
 * lives in memory only. Needs an OAuth "Web application" client id whose
 * authorized JavaScript origins include http://localhost:8765 (see README).
 */
"use strict";

const Drive = (() => {
  const SCOPE = "https://www.googleapis.com/auth/drive.file";
  const API = "https://www.googleapis.com/drive/v3";
  const UPLOAD = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,name,webViewLink";
  let clientId = "", token = null, expires = 0, folderId = null, gisLoading = null;

  function loadGis() {
    if (window.google?.accounts?.oauth2) return Promise.resolve();
    if (!gisLoading) {
      gisLoading = new Promise((ok, fail) => {
        const s = document.createElement("script");
        s.src = "https://accounts.google.com/gsi/client"; s.async = true;
        s.onload = ok; s.onerror = () => fail(new Error("no se pudo cargar el inicio de sesión de Google"));
        document.head.appendChild(s);
      });
    }
    return gisLoading;
  }

  async function getToken() {
    if (token && Date.now() < expires - 60000) return token;
    await loadGis();
    return new Promise((ok, fail) => {
      const client = google.accounts.oauth2.initTokenClient({
        client_id: clientId, scope: SCOPE,
        callback: (r) => {
          if (r.error) return fail(new Error(r.error_description || r.error));
          token = r.access_token; expires = Date.now() + Number(r.expires_in || 3600) * 1000; ok(token);
        },
        error_callback: (e) => fail(new Error(e.message || e.type || "inicio de sesión cancelado")),
      });
      client.requestAccessToken({ prompt: token ? "" : "consent" });
    });
  }

  async function call(url, opt = {}) {
    const t = await getToken();
    const r = await fetch(url, { ...opt, headers: { ...(opt.headers || {}), Authorization: `Bearer ${t}` } });
    if (r.status === 401) { token = null; throw new Error("la sesión de Google venció, probá de nuevo"); }
    const data = r.status === 204 ? {} : await r.json();
    if (!r.ok) throw new Error(data.error?.message || r.statusText);
    return data;
  }

  async function folder() {
    if (folderId) return folderId;
    const q = encodeURIComponent("name='ChordBinder' and mimeType='application/vnd.google-apps.folder' and trashed=false");
    const found = await call(`${API}/files?q=${q}&fields=files(id)&spaces=drive`);
    if (found.files?.length) return (folderId = found.files[0].id);
    const made = await call(`${API}/files?fields=id`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "ChordBinder", mimeType: "application/vnd.google-apps.folder" }),
    });
    return (folderId = made.id);
  }

  async function upload(blob, name, props) {
    const parent = await folder();
    const meta = { name, mimeType: "application/pdf", parents: [parent], appProperties: props,
      description: "Hojas de guitarra generadas con ChordBinder (uso personal)." };
    const form = new FormData();
    form.append("metadata", new Blob([JSON.stringify(meta)], { type: "application/json" }));
    form.append("file", blob, name);
    return call(UPLOAD, { method: "POST", body: form });
  }

  async function list() {
    const parent = await folder();
    const q = encodeURIComponent(`'${parent}' in parents and trashed=false and mimeType='application/pdf'`);
    const fields = "files(id,name,webViewLink,createdTime,appProperties)";
    const res = await call(`${API}/files?q=${q}&fields=${fields}&orderBy=createdTime desc&pageSize=500`);
    return res.files || [];
  }

  async function trash(id) {
    return call(`${API}/files/${encodeURIComponent(id)}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ trashed: true }),
    });
  }

  return {
    init(id) { if (id !== clientId) { clientId = id || ""; token = null; folderId = null; } },
    configured() { return Boolean(clientId); },
    upload, list, trash,
  };
})();
