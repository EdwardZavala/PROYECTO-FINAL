/* Utilidades de interfaz: menú por rol, protección de páginas, avisos y tiempo real. */
const UI = (() => {
  const MENU = [
    { href: "/dashboard/", texto: "Panel", icono: "bi-speedometer2", roles: ["ADMIN", "SUPERVISOR"] },
    { href: "/pos/", texto: "Vender", icono: "bi-cart-check", roles: ["ADMIN", "SUPERVISOR", "CAJERO"] },
    { href: "/caja/", texto: "Caja", icono: "bi-cash-stack", roles: ["ADMIN", "SUPERVISOR", "CAJERO"] },
    { href: "/ventas/", texto: "Ventas", icono: "bi-receipt", roles: ["ADMIN", "SUPERVISOR", "CAJERO"] },
    { href: "/inventario/", texto: "Inventario", icono: "bi-box-seam", roles: ["ADMIN", "SUPERVISOR", "CAJERO"] },
    { href: "/compras/", texto: "Compras", icono: "bi-truck", roles: ["ADMIN"] },
    { href: "/reportes/", texto: "Reportes", icono: "bi-bar-chart-line", roles: ["ADMIN", "SUPERVISOR"] },
  ];

  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const soles = (v) => "S/ " + Number(v ?? 0).toLocaleString("es-PE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const fecha = (iso) => (iso ? new Date(iso).toLocaleString("es-PE") : "—");
  const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

  function toast(mensaje, tipo = "success") {
    let caja = document.getElementById("toasts");
    if (!caja) {
      caja = document.createElement("div");
      caja.id = "toasts";
      caja.className = "toast-container position-fixed top-0 end-0 p-3";
      caja.style.zIndex = 2000;
      document.body.appendChild(caja);
    }
    const el = document.createElement("div");
    el.className = `toast align-items-center text-bg-${tipo} border-0`;
    el.innerHTML = `<div class="d-flex"><div class="toast-body">${esc(mensaje)}</div>
      <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>`;
    caja.appendChild(el);
    const t = new bootstrap.Toast(el, { delay: tipo === "danger" ? 7000 : 4000 });
    el.addEventListener("hidden.bs.toast", () => el.remove());
    t.show();
  }

  function error(e) {
    toast(e instanceof API.ErrorApi ? e.message : "No se pudo conectar con el servidor.", "danger");
  }

  function construirMenu(s) {
    const items = MENU.filter((m) => m.roles.includes(s.usuario.rol))
      .map((m) => `<li class="nav-item"><a class="nav-link ${location.pathname === m.href ? "active" : ""}" href="${m.href}">
        <i class="bi ${m.icono}"></i> ${m.texto}</a></li>`).join("");
    document.getElementById("menu").innerHTML = `
      <div class="container-fluid">
        <span class="navbar-brand"><i class="bi bi-shop"></i> EdwardsMarket POS</span>
        <button class="navbar-toggler" data-bs-toggle="collapse" data-bs-target="#menu-items"><span class="navbar-toggler-icon"></span></button>
        <div class="collapse navbar-collapse" id="menu-items">
          <ul class="navbar-nav me-auto">${items}</ul>
          <span class="navbar-text me-3"><span id="ws-punto" class="ws-punto" title="Tiempo real: desconectado"></span>
            ${esc(s.usuario.nombre)} <span class="badge text-bg-secondary">${esc(s.usuario.rol)}</span></span>
          <button class="btn btn-outline-light btn-sm" id="btn-salir"><i class="bi bi-box-arrow-right"></i> Salir</button>
        </div>
      </div>`;
    document.getElementById("btn-salir").addEventListener("click", API.salir);
  }

  /* Protege la página: exige sesión y que el rol esté en data-roles del <body>. */
  function iniciar() {
    const s = API.sesion();
    if (!s || !s.usuario) { location.href = "/"; return false; }
    construirMenu(s);
    const permitidos = (document.body.dataset.roles || "").split(",").filter(Boolean);
    if (permitidos.length && !permitidos.includes(s.usuario.rol)) {
      document.getElementById("contenido").innerHTML = `<div class="alert alert-danger">
        <h5>Acceso denegado</h5>Tu rol (${esc(s.usuario.rol)}) no tiene permiso para ver esta sección.</div>`;
      return false;
    }
    return true;
  }

  function estadoWS(conectado) {
    const p = document.getElementById("ws-punto");
    if (!p) return;
    p.classList.toggle("on", conectado);
    p.title = conectado ? "Tiempo real: conectado" : "Tiempo real: desconectado";
  }

  /* WebSocket de stock y alertas. `alRecibir(evento)` se llama con cada mensaje. */
  function tiempoReal(alRecibir) {
    let intentos = 0;
    const abrir = () => {
      const s = API.sesion();
      if (!s) return;
      const protocolo = location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${protocolo}://${location.host}/ws/alertas-stock/?token=${encodeURIComponent(s.access)}`);
      ws.onopen = () => { intentos = 0; estadoWS(true); };
      ws.onmessage = (m) => {
        let d;
        try { d = JSON.parse(m.data); } catch { return; }
        if (d.tipo === "alerta_stock") toast("⚠ " + d.mensaje, "warning");
        if (alRecibir) alRecibir(d);
      };
      ws.onclose = () => {
        estadoWS(false);
        intentos += 1;
        setTimeout(async () => { await API.refrescar(); abrir(); }, Math.min(15000, 1000 * 2 ** intentos));
      };
    };
    abrir();
  }

  const badgeStock = (estado) => {
    const clase = { DISPONIBLE: "success", "STOCK BAJO": "warning", AGOTADO: "danger" }[estado] || "secondary";
    return `<span class="badge text-bg-${clase}">${esc(estado)}</span>`;
  };

  return { esc, soles, fecha, debounce, toast, error, iniciar, tiempoReal, badgeStock };
})();
