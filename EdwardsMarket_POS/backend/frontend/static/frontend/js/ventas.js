(() => {
  if (!UI.iniciar()) return;
  const { esc, soles, fecha } = UI;
  const $ = (id) => document.getElementById(id);
  const rol = API.sesion().usuario.rol;
  const puedeAnular = rol === "ADMIN" || rol === "SUPERVISOR";
  const TAM = 20;
  let pagina = 1, total = 0, ventas = [], anulandoId = null;
  const modalDetalle = new bootstrap.Modal($("modal-detalle"));
  const modalAnular = new bootstrap.Modal($("modal-anular"));

  async function cargar() {
    const params = new URLSearchParams({ page: pagina });
    if ($("f-estado").value) params.set("estado", $("f-estado").value);
    if ($("f-metodo").value) params.set("metodo_pago", $("f-metodo").value);
    try {
      const d = await API.get("/api/ventas/?" + params);
      ventas = d.results; total = d.count;
      $("tabla").innerHTML = ventas.map((v) => `
        <tr data-id="${v.id}" class="${v.estado === "ANULADA" ? "text-decoration-line-through text-muted" : ""}">
          <td>${v.id}</td><td>${fecha(v.creado_en)}</td><td>${esc(v.cajero_nombre)}</td><td>${esc(v.metodo_pago)}</td>
          <td class="text-end">${soles(v.descuento)}</td><td class="text-end fw-bold">${soles(v.total)}</td>
          <td><span class="badge text-bg-${v.estado === "COMPLETADA" ? "success" : "secondary"}">${esc(v.estado)}</span></td>
          <td class="text-nowrap"><button class="btn btn-sm btn-outline-primary btn-ver">Ver</button>
            ${puedeAnular && v.estado === "COMPLETADA" ? `<button class="btn btn-sm btn-outline-danger btn-anular">Anular</button>` : ""}</td>
        </tr>`).join("") || `<tr><td colspan="8" class="text-center text-muted">Sin ventas.</td></tr>`;
      const paginas = Math.max(1, Math.ceil(total / TAM));
      $("info").textContent = `Página ${pagina} de ${paginas} · ${total} ventas`;
      $("ant").disabled = pagina <= 1;
      $("sig").disabled = pagina >= paginas;
    } catch (e) { UI.error(e); }
  }

  $("ant").addEventListener("click", () => { pagina -= 1; cargar(); });
  $("sig").addEventListener("click", () => { pagina += 1; cargar(); });
  ["f-estado", "f-metodo"].forEach((id) => $(id).addEventListener("change", () => { pagina = 1; cargar(); }));

  $("tabla").addEventListener("click", (e) => {
    const fila = e.target.closest("tr");
    if (!fila) return;
    const v = ventas.find((x) => x.id === Number(fila.dataset.id));
    if (!v) return;
    if (e.target.closest(".btn-ver")) {
      $("detalle-titulo").textContent = `Venta #${v.id}`;
      $("detalle-cuerpo").innerHTML = `
        <table class="table table-sm"><thead><tr><th>Producto</th><th>Cant.</th><th class="text-end">P. unit.</th><th class="text-end">Subtotal</th></tr></thead>
        <tbody>${v.detalles.map((d) => `<tr><td>${esc(d.producto_nombre)}</td><td>${d.cantidad}</td>
          <td class="text-end">${soles(d.precio_unitario)}</td><td class="text-end">${soles(d.subtotal)}</td></tr>`).join("")}</tbody></table>
        <dl class="row mb-0 small"><dt class="col-8">Base imponible</dt><dd class="col-4 text-end">${soles(v.subtotal)}</dd>
        <dt class="col-8">IGV</dt><dd class="col-4 text-end">${soles(v.igv)}</dd>
        <dt class="col-8">Descuento</dt><dd class="col-4 text-end">${soles(v.descuento)}</dd>
        <dt class="col-8">Total</dt><dd class="col-4 text-end fw-bold">${soles(v.total)}</dd></dl>
        ${v.motivo_anulacion ? `<div class="alert alert-secondary mt-3 mb-0">Motivo de anulación: ${esc(v.motivo_anulacion)}</div>` : ""}`;
      modalDetalle.show();
    }
    if (e.target.closest(".btn-anular")) {
      anulandoId = v.id;
      $("anular-titulo").textContent = `Anular venta #${v.id} (${soles(v.total)})`;
      $("motivo").value = "";
      modalAnular.show();
    }
  });

  $("form-anular").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await API.post(`/api/ventas/${anulandoId}/anular/`, { motivo: $("motivo").value.trim() });
      modalAnular.hide();
      UI.toast(`Venta #${anulandoId} anulada. Stock repuesto.`);
      cargar();
    } catch (err) { UI.error(err); }
  });

  cargar();
})();
