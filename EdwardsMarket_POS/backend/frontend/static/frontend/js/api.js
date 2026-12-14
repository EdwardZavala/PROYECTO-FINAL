/* Cliente de la API REST: agrega el token JWT en las cabeceras, renueva el token
   y convierte los errores del servidor en mensajes legibles para la interfaz. */
const API = (() => {
  const CLAVE = "pos_sesion";

  function extraerMensaje(d) {
    if (!d) return "Error del servidor.";
    if (typeof d === "string") return d;
    if (d.error) return d.error;
    if (d.detail) return typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail);
    return Object.entries(d)
      .map(([campo, v]) => `${campo}: ${Array.isArray(v) ? v.join(" ") : typeof v === "object" ? JSON.stringify(v) : v}`)
      .join(" | ");
  }

  class ErrorApi extends Error {
    constructor(estado, datos) {
      super(extraerMensaje(datos));
      this.estado = estado;
      this.datos = datos;
      this.codigo = datos && datos.codigo ? datos.codigo : null;
    }
  }

  function sesion() {
    try { return JSON.parse(localStorage.getItem(CLAVE)); } catch { return null; }
  }
  function guardar(s) { localStorage.setItem(CLAVE, JSON.stringify(s)); }
  function salir() { localStorage.removeItem(CLAVE); location.href = "/"; }

  async function refrescar() {
    const s = sesion();
    if (!s || !s.refresh) return false;
    try {
      const r = await fetch("/api/auth/refresh/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh: s.refresh }),
      });
      if (!r.ok) return false;
      const d = await r.json();
      s.access = d.access;
      if (d.refresh) s.refresh = d.refresh;
      guardar(s);
      return true;
    } catch { return false; }
  }

  async function pedir(metodo, url, cuerpo, reintentar = true) {
    const s = sesion();
    const cabeceras = { "Content-Type": "application/json" };
    if (s && s.access) cabeceras.Authorization = "Bearer " + s.access;
    const r = await fetch(url, {
      method: metodo,
      headers: cabeceras,
      body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
    });
    if (r.status === 401 && reintentar && (await refrescar())) return pedir(metodo, url, cuerpo, false);
    if (r.status === 401) { salir(); throw new ErrorApi(401, { error: "Tu sesión expiró." }); }
    const texto = await r.text();
    let datos = null;
    if (texto) {
      try { datos = JSON.parse(texto); } catch { datos = { error: "Respuesta inesperada del servidor." }; }
    }
    if (!r.ok) throw new ErrorApi(r.status, datos);
    return datos;
  }

  return {
    ErrorApi, sesion, guardar, salir, refrescar,
    get: (u) => pedir("GET", u),
    post: (u, c = {}) => pedir("POST", u, c),
    put: (u, c) => pedir("PUT", u, c),
    patch: (u, c) => pedir("PATCH", u, c),
    borrar: (u) => pedir("DELETE", u),
  };
})();
