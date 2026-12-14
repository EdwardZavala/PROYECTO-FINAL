(() => {
  if (!UI.iniciar()) return;
  const { esc, soles, fecha } = UI;
  const $ = (id) => document.getElementById(id);
  const lineas = new Map(); // producto_id -> { p, cantidad, costo }
  let resultados = [];
  let secuencia = 0;
  const modalProveedor = new bootstrap.Modal($("modal-proveedor"));

  async function cargarProveedores(seleccionar) {
    try {
      const d = await API.get("/api/proveedores/");
      $("proveedor").innerHTML = d.results.map((p) => `<option value="${p.id}">${esc(p.nombre)} (${esc(p.ruc)})</option>`).join("")
        || `<option value="">— Primero crea un proveedor —</option>`;
      if (seleccionar) $("proveedor").value = seleccionar;
      actualizarBoton();
    } catch (e) { UI.error(e); }
  }

  $("btn-proveedor").addEventListener("click", () => modalProveedor.show());
  $("form-proveedor").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const nuevo = await API.post("/api/proveedores/", {
        nombre: $("pv-nombre").value.trim(), ruc: $("pv-ruc").value.trim(),
        telefono: $("pv-telefono").value.trim(), contacto: $("pv-contacto").value.trim(),
      });
      modalProveedor.hide();
      e.target.reset();
      UI.toast("Proveedor creado.");
      cargarProveedores(nuevo.id);
    } catch (err) { UI.error(err); }
  });

  /* ---------- Búsqueda de productos ---------- */
  $("buscador").addEventListener("input", UI.debounce(async () => {
    const q = $("buscador").value.trim();
    const mia = ++secuencia;
    if (!q) { resultados = []; $("resultados").innerHTML = ""; return; }
    try {
      const lista = await API.get("/api/productos/buscar/?q=" + encodeURIComponent(q));
      if (mia !== secuencia) return;
      resultados = lista;
      $("resultados").innerHTML = lista.map((p) => `
        <button type="button" class="list-group-item list-group-item-action d-flex justify-content-between" data-id="${p.id}">
          <span>${esc(p.nombre)} <small class="text-muted">${esc(p.codigo_barra)}</small></span>
          <span class="text-muted">Stock: ${p.stock_actual}</span></button>`).join("")
        || `<div class="text-muted p-2">Sin resultados.</div>`;
    } catch (e) { UI.error(e); }
  }, 250));

  $("resultados").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-id]");
    if (!b) return;
    const p = resultados.find((x) => x.id === Number(b.dataset.id));
    if (!p) return;
    const existente = lineas.get(p.id);
    if (existente) existente.cantidad += 1;
    else lineas.set(p.id, { p, cantidad: 1, costo: Number(p.costo ?? 0) });
    $("buscador").value = "";
    $("resultados").innerHTML = "";
    pintar();
  });

  /* ---------- Líneas ---------- */
  function pintar() {
    $("lineas").innerHTML = lineas.size
      ? [...lineas.values()].map(({ p, cantidad, costo }) => `
        <tr data-id="${p.id}"><td>${esc(p.nombre)}</td>
          <td><input type="number" min="1" class="form-control form-control-sm cantidad-input in-cant" value="${cantidad}"></td>
          <td><input type="number" min="0" step="0.01" class="form-control form-control-sm cantidad-input in-costo" value="${costo}"></td>
          <td class="text-end">${soles(cantidad * costo)}</td>
          <td><button class="btn btn-sm btn-outline-danger btn-quitar"><i class="bi bi-x"></i></button></td></tr>`).join("")
      : `<tr><td colspan="5" class="text-center text-muted">Sin productos.</td></tr>`;
    const total = [...lineas.values()].reduce((s, l) => s + l.cantidad * l.costo, 0);
    $("total").textContent = soles(total);
    actualizarBoton();
  }

  function actualizarBoton() {
    $("btn-registrar").disabled = !(lineas.size && $("proveedor").value);
  }

  $("lineas").addEventListener("change", (e) => {
    const fila = e.target.closest("tr");
    if (!fila) return;
    const l = lineas.get(Number(fila.dataset.id));
    if (e.target.classList.contains("in-cant")) l.cantidad = Math.max(1, parseInt(e.target.value, 10) || 1);
    if (e.target.classList.contains("in-costo")) l.costo = Math.max(0, Number(e.target.value) || 0);
    pintar();
  });
  $("lineas").addEventListener("click", (e) => {
    const b = e.target.closest(".btn-quitar");
    if (!b) return;
    lineas.delete(Number(b.closest("tr").dataset.id));
    pintar();
  });
  $("proveedor").addEventListener("change", actualizarBoton);

  $("btn-registrar").addEventListener("click", async () => {
    $("btn-registrar").disabled = true;
    try {
      const c = await API.post("/api/compras/", {
        proveedor_id: Number($("proveedor").value),
        items: [...lineas.values()].map((l) => ({ producto_id: l.p.id, cantidad: l.cantidad, costo_unitario: l.costo.toFixed(2) })),
      });
      UI.toast(`Compra #${c.id} registrada por ${soles(c.total)}. Stock actualizado.`);
      lineas.clear();
      pintar();
      cargarHistorial();
    } catch (e) {
      UI.error(e);
      actualizarBoton();
    }
  });

  async function cargarHistorial() {
    try {
      const d = await API.get("/api/compras/");
      $("historial").innerHTML = d.results.map((c) => `
        <li class="list-group-item"><div class="d-flex justify-content-between">
          <strong>#${c.id} · ${esc(c.proveedor_nombre)}</strong><span>${soles(c.total)}</span></div>
          <small class="text-muted">${fecha(c.creado_en)}</small>
          <div class="small">${c.detalles.map((x) => `${x.cantidad} × ${esc(x.producto_nombre)}`).join(", ")}</div></li>`).join("")
        || `<li class="list-group-item text-muted">Aún no hay compras.</li>`;
    } catch (e) { UI.error(e); }
  }

  cargarProveedores();
  cargarHistorial();
})();
