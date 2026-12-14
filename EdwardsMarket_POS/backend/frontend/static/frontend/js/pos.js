(() => {
  if (!UI.iniciar()) return;
  const { esc, soles } = UI;
  const rol = API.sesion().usuario.rol;
  const $ = (id) => document.getElementById(id);

  const carrito = new Map(); // producto_id -> { p, cantidad }
  let resultados = [];
  let cajaAbierta = false;
  let totalActual = 0;
  let secuencia = 0;

  /* ---------- Caja ---------- */
  async function cargarCaja() {
    const banner = $("banner-caja");
    try {
      const d = await API.get("/api/cajas/actual/");
      cajaAbierta = true;
      banner.className = "alert alert-success py-2";
      banner.innerHTML = `<i class="bi bi-check-circle"></i> ${esc(d.caja.nombre)} abierta · saldo esperado <strong>${soles(d.saldo_esperado)}</strong>`;
    } catch (e) {
      cajaAbierta = false;
      banner.className = "alert alert-warning py-2";
      banner.innerHTML = `<i class="bi bi-exclamation-triangle"></i> No tienes una caja abierta. <a href="/caja/" class="alert-link">Abrir caja</a> para poder vender.`;
    }
    actualizarBotonCobrar();
  }

  /* ---------- Políticas de descuento ---------- */
  async function cargarPoliticas() {
    try {
      const lista = await API.get("/api/ventas/politicas/");
      $("politica").innerHTML = lista
        .filter((p) => p.codigo !== "MANUAL" || rol !== "CAJERO")
        .map((p) => `<option value="${esc(p.codigo)}">${esc(p.descripcion)}</option>`).join("");
    } catch (e) { UI.error(e); }
  }

  /* ---------- Búsqueda ---------- */
  async function buscar() {
    const q = $("buscador").value.trim();
    const mia = ++secuencia;
    if (!q) { resultados = []; pintarResultados(); return; }
    try {
      const lista = await API.get("/api/productos/buscar/?q=" + encodeURIComponent(q));
      if (mia !== secuencia) return; // llegó una búsqueda más nueva
      resultados = lista;
      pintarResultados();
    } catch (e) { UI.error(e); }
  }

  function pintarResultados() {
    const cont = $("resultados");
    if (!resultados.length) {
      cont.innerHTML = $("buscador").value.trim() ? `<div class="text-muted p-2">Sin resultados.</div>` : "";
      return;
    }
    cont.innerHTML = resultados.map((p) => `
      <div class="list-group-item resultado d-flex justify-content-between align-items-center ${p.stock_actual === 0 ? "sin-stock" : ""}" data-id="${p.id}">
        <div><div class="fw-semibold">${esc(p.nombre)}</div>
          <small class="text-muted">${esc(p.codigo_barra)} · ${esc(p.categoria_nombre)}</small></div>
        <div class="text-end"><div class="fw-bold">${soles(p.precio_venta)}</div>
          <span data-stock="${p.id}">${UI.badgeStock(p.stock_estado)} ${p.stock_actual}</span></div>
      </div>`).join("");
  }

  $("resultados").addEventListener("click", (e) => {
    const fila = e.target.closest(".resultado");
    if (!fila) return;
    const p = resultados.find((x) => x.id === Number(fila.dataset.id));
    if (p) agregar(p);
  });

  $("buscador").addEventListener("input", UI.debounce(buscar, 250));
  $("buscador").addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const q = $("buscador").value.trim().toLowerCase();
    const exacto = resultados.find((p) => p.codigo_barra.toLowerCase() === q);
    const elegido = exacto || (resultados.length === 1 ? resultados[0] : null);
    if (elegido) { agregar(elegido); $("buscador").value = ""; resultados = []; pintarResultados(); }
    else buscar();
  });

  /* ---------- Ticket ---------- */
  function agregar(p) {
    if (p.stock_actual <= 0) { UI.toast(`"${p.nombre}" está agotado.`, "warning"); return; }
    const actual = carrito.get(p.id);
    const nueva = actual ? actual.cantidad + 1 : 1;
    if (nueva > p.stock_actual) { UI.toast(`Solo hay ${p.stock_actual} unidades de "${p.nombre}".`, "warning"); return; }
    carrito.set(p.id, { p, cantidad: nueva });
    pintarTicket();
  }

  function pintarTicket() {
    const cuerpo = $("ticket");
    if (!carrito.size) {
      cuerpo.innerHTML = `<tr><td colspan="4" class="text-muted text-center">Agrega productos…</td></tr>`;
    } else {
      cuerpo.innerHTML = [...carrito.values()].map(({ p, cantidad }) => `
        <tr data-id="${p.id}">
          <td>${esc(p.nombre)}<div class="small text-muted">${soles(p.precio_venta)} c/u</div></td>
          <td><input type="number" class="form-control form-control-sm cantidad-input" min="1" max="${p.stock_actual}" value="${cantidad}"></td>
          <td class="text-end">${soles(p.precio_venta * cantidad)}</td>
          <td><button class="btn btn-sm btn-outline-danger btn-quitar" title="Quitar"><i class="bi bi-x"></i></button></td>
        </tr>`).join("");
    }
    recalcular();
  }

  $("ticket").addEventListener("change", (e) => {
    if (!e.target.classList.contains("cantidad-input")) return;
    const id = Number(e.target.closest("tr").dataset.id);
    const linea = carrito.get(id);
    let n = parseInt(e.target.value, 10);
    if (!Number.isInteger(n) || n < 1) n = 1;
    if (n > linea.p.stock_actual) { n = linea.p.stock_actual; UI.toast(`Máximo disponible: ${n}.`, "warning"); }
    linea.cantidad = n;
    pintarTicket();
  });
  $("ticket").addEventListener("click", (e) => {
    const b = e.target.closest(".btn-quitar");
    if (!b) return;
    carrito.delete(Number(b.closest("tr").dataset.id));
    pintarTicket();
  });
  $("btn-limpiar").addEventListener("click", () => { carrito.clear(); pintarTicket(); });

  /* ---------- Totales (calculados por el servidor) ---------- */
  function datosVenta() {
    const politica = $("politica").value || "NINGUNA";
    return {
      politica,
      descuento: politica === "MANUAL" ? Number($("monto-manual").value || 0) : 0,
      items: [...carrito.values()].map(({ p, cantidad }) => ({ producto_id: p.id, cantidad })),
    };
  }

  const recalcular = UI.debounce(async () => {
    $("aviso").textContent = "";
    if (!carrito.size) { pintarTotales(null); return; }
    try {
      pintarTotales(await API.post("/api/ventas/previsualizar/", datosVenta()));
    } catch (e) {
      pintarTotales(null);
      $("aviso").textContent = e instanceof API.ErrorApi ? e.message : "No se pudo calcular el ticket.";
    }
  }, 200);

  function pintarTotales(t) {
    totalActual = t ? Number(t.total) : 0;
    $("t-subtotal").textContent = soles(t ? t.bruto : 0);
    $("t-descuento").textContent = "- " + soles(t ? t.descuento : 0);
    $("t-igv").textContent = soles(t ? t.igv : 0);
    $("t-total").textContent = soles(totalActual);
    calcularVuelto();
    actualizarBotonCobrar();
  }

  function calcularVuelto() {
    const recibido = Number($("recibido").value || 0);
    $("vuelto").textContent = soles(Math.max(0, recibido - totalActual));
  }

  function actualizarBotonCobrar() {
    $("btn-cobrar").disabled = !(cajaAbierta && carrito.size && totalActual > 0);
  }

  $("politica").addEventListener("change", () => {
    $("caja-manual").classList.toggle("d-none", $("politica").value !== "MANUAL");
    recalcular();
  });
  $("monto-manual").addEventListener("input", recalcular);
  $("recibido").addEventListener("input", calcularVuelto);
  $("metodo").addEventListener("change", () => {
    $("caja-recibido").classList.toggle("d-none", $("metodo").value !== "EFECTIVO");
  });

  /* ---------- Cobrar ---------- */
  $("btn-cobrar").addEventListener("click", async () => {
    const metodo = $("metodo").value;
    const recibido = Number($("recibido").value || 0);
    if (metodo === "EFECTIVO" && $("recibido").value && recibido < totalActual) {
      UI.toast("El monto recibido es menor al total.", "warning");
      return;
    }
    $("btn-cobrar").disabled = true;
    try {
      const venta = await API.post("/api/ventas/", { ...datosVenta(), metodo_pago: metodo });
      const vuelto = metodo === "EFECTIVO" && recibido > 0 ? ` · vuelto ${soles(recibido - Number(venta.total))}` : "";
      UI.toast(`Venta #${venta.id} registrada: ${soles(venta.total)}${vuelto}`, "success");
      carrito.clear();
      $("recibido").value = "";
      pintarTicket();
      cargarCaja();
      $("buscador").focus();
    } catch (e) {
      UI.error(e);
      cargarCaja();
    } finally {
      actualizarBotonCobrar();
    }
  });

  /* ---------- Tiempo real: el stock se actualiza solo ---------- */
  UI.tiempoReal((ev) => {
    if (ev.tipo !== "stock_actualizado") return;
    const p = resultados.find((x) => x.id === ev.producto_id);
    if (p) {
      p.stock_actual = ev.stock_actual;
      p.stock_estado = ev.stock_estado;
      const celda = document.querySelector(`[data-stock="${ev.producto_id}"]`);
      if (celda) celda.innerHTML = `${UI.badgeStock(ev.stock_estado)} ${ev.stock_actual}`;
    }
    const linea = carrito.get(ev.producto_id);
    if (linea) {
      linea.p.stock_actual = ev.stock_actual;
      if (linea.cantidad > ev.stock_actual) {
        linea.cantidad = Math.max(0, ev.stock_actual);
        if (!linea.cantidad) carrito.delete(ev.producto_id);
        UI.toast(`El stock de "${ev.nombre}" cambió; se ajustó el ticket.`, "warning");
      }
      pintarTicket();
    }
  });

  cargarPoliticas();
  cargarCaja();
})();
