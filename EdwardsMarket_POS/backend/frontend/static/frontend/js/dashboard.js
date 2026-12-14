(() => {
  if (!UI.iniciar()) return;
  const { esc, soles } = UI;
  const $ = (id) => document.getElementById(id);
  const rol = API.sesion().usuario.rol;

  const tarjeta = (titulo, valor, pie = "", clase = "") => `
    <div class="col-6 col-lg-3"><div class="card tarjeta-dato h-100"><div class="card-body">
      <div class="text-muted small">${titulo}</div><div class="valor ${clase}">${valor}</div>
      <div class="small text-muted">${pie}</div></div></div></div>`;

  async function cargar() {
    const [ventas, caja, criticos, alertas] = await Promise.allSettled([
      API.get("/api/reportes/ventas-del-dia/"),
      API.get("/api/cajas/actual/"),
      API.get("/api/reportes/stock-critico/"),
      API.get("/api/notificaciones/?leida=false"),
    ]);

    const v = ventas.status === "fulfilled" ? ventas.value : null;
    const c = caja.status === "fulfilled" ? caja.value : null;
    const k = criticos.status === "fulfilled" ? criticos.value : [];
    const a = alertas.status === "fulfilled" ? alertas.value.count : 0;

    $("tarjetas").innerHTML =
      tarjeta("Ventas de hoy", v ? soles(v.total_vendido) : "—", v ? `${v.numero_ventas} ventas` : "", "text-success") +
      tarjeta("Mi caja", c ? soles(c.saldo_esperado) : "Cerrada", c ? esc(c.caja.nombre) : "No tienes una caja abierta") +
      tarjeta("Productos en stock crítico", k.length, "bajo o igual al mínimo", k.length ? "text-danger" : "") +
      tarjeta("Alertas sin leer", a, "notificaciones de stock", a ? "text-warning" : "");

    $("criticos").innerHTML = k.slice(0, 8).map((p) => `
      <li class="list-group-item d-flex justify-content-between align-items-center">
        <span>${esc(p.nombre)}</span><span>${UI.badgeStock(p.stock_estado)} <strong class="ms-1">${p.stock_actual}</strong></span></li>`).join("")
      || `<li class="list-group-item text-muted">Todo el inventario está sobre el mínimo.</li>`;

    const accesos = [
      ["/pos/", "bi-cart-check", "Nueva venta", "primary"], ["/caja/", "bi-cash-stack", "Gestionar caja", "outline-primary"],
      ["/inventario/", "bi-box-seam", "Inventario", "outline-primary"], ["/reportes/", "bi-bar-chart-line", "Reportes", "outline-primary"],
    ];
    if (rol === "ADMIN") accesos.push(["/compras/", "bi-truck", "Registrar compra", "outline-primary"]);
    $("accesos").innerHTML = accesos.map(([href, icono, texto, clase]) =>
      `<a href="${href}" class="btn btn-${clase}"><i class="bi ${icono}"></i> ${texto}</a>`).join("");
  }

  UI.tiempoReal((ev) => { if (ev.tipo === "stock_actualizado" || ev.tipo === "alerta_stock") cargar(); });
  cargar();
})();
