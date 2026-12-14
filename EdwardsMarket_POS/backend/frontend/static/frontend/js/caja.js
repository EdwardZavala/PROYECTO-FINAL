(() => {
  if (!UI.iniciar()) return;
  const { esc, soles, fecha } = UI;
  const $ = (id) => document.getElementById(id);
  const panel = $("panel-caja");

  async function cargar() {
    let resumen = null;
    try { resumen = await API.get("/api/cajas/actual/"); } catch (e) {
      if (!(e instanceof API.ErrorApi) || e.estado !== 409) UI.error(e);
    }
    resumen ? pintarAbierta(resumen) : pintarApertura();
    cargarHistorial();
  }

  function pintarApertura() {
    panel.innerHTML = `
      <div class="card"><div class="card-header fw-semibold"><i class="bi bi-unlock"></i> Abrir caja</div>
        <div class="card-body">
          <p class="text-muted small">No tienes una caja abierta. Registra el saldo inicial para empezar a vender.</p>
          <form id="form-apertura">
            <div class="mb-3"><label class="form-label">Nombre de la caja</label>
              <input id="ap-nombre" class="form-control" value="Caja principal" maxlength="50" required></div>
            <div class="mb-3"><label class="form-label">Saldo inicial (S/)</label>
              <input id="ap-saldo" type="number" min="0" step="0.01" class="form-control" value="0" required></div>
            <button class="btn btn-primary w-100">Abrir caja</button>
          </form>
        </div></div>`;
    $("form-apertura").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await API.post("/api/cajas/apertura/", { nombre: $("ap-nombre").value.trim(), saldo_inicial: $("ap-saldo").value });
        UI.toast("Caja abierta correctamente.");
        cargar();
      } catch (err) { UI.error(err); }
    });
  }

  function pintarAbierta(r) {
    const c = r.caja;
    panel.innerHTML = `
      <div class="card mb-3"><div class="card-header fw-semibold d-flex justify-content-between">
          <span><i class="bi bi-unlock"></i> ${esc(c.nombre)}</span><span class="badge text-bg-success">ABIERTA</span></div>
        <div class="card-body">
          <dl class="row mb-0">
            <dt class="col-7">Abierta desde</dt><dd class="col-5 text-end">${fecha(c.fecha_apertura)}</dd>
            <dt class="col-7">Saldo inicial</dt><dd class="col-5 text-end">${soles(c.saldo_inicial)}</dd>
            <dt class="col-7">Ingresos</dt><dd class="col-5 text-end text-success">+ ${soles(r.ingresos)}</dd>
            <dt class="col-7">Egresos</dt><dd class="col-5 text-end text-danger">- ${soles(r.egresos)}</dd>
            <dt class="col-7 border-top pt-2">Saldo esperado</dt><dd class="col-5 text-end border-top pt-2 fs-5 fw-bold">${soles(r.saldo_esperado)}</dd>
          </dl>
        </div></div>
      <div class="card mb-3"><div class="card-header fw-semibold">Movimiento manual</div>
        <div class="card-body"><form id="form-mov" class="row g-2">
          <div class="col-4"><select id="mv-tipo" class="form-select"><option>INGRESO</option><option>EGRESO</option></select></div>
          <div class="col-8"><input id="mv-monto" type="number" min="0.01" step="0.01" class="form-control" placeholder="Monto S/" required></div>
          <div class="col-12"><input id="mv-concepto" class="form-control" placeholder="Concepto (ej. pago de delivery)" maxlength="200" required></div>
          <div class="col-12"><button class="btn btn-outline-primary w-100">Registrar movimiento</button></div>
        </form></div></div>
      <div class="card"><div class="card-header fw-semibold"><i class="bi bi-lock"></i> Cerrar caja</div>
        <div class="card-body"><form id="form-cierre">
          <label class="form-label">Dinero contado en caja (S/)</label>
          <input id="ci-contado" type="number" min="0" step="0.01" class="form-control mb-2" required>
          <button class="btn btn-danger w-100">Cerrar caja</button>
        </form><div id="resultado-cierre" class="mt-3"></div></div></div>`;

    $("form-mov").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await API.post(`/api/cajas/${c.id}/movimientos/`, {
          tipo: $("mv-tipo").value, monto: $("mv-monto").value, concepto: $("mv-concepto").value.trim(),
        });
        UI.toast("Movimiento registrado.");
        cargar();
      } catch (err) { UI.error(err); }
    });

    $("form-cierre").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!confirm("¿Cerrar la caja? Ya no podrás registrar ventas en ella.")) return;
      try {
        const d = await API.post(`/api/cajas/${c.id}/cierre/`, { monto_contado: $("ci-contado").value });
        const dif = Number(d.diferencia);
        const clase = dif === 0 ? "success" : dif > 0 ? "info" : "danger";
        const texto = dif === 0 ? "Caja cuadrada" : dif > 0 ? "Sobrante" : "Faltante";
        panel.innerHTML = `
          <div class="card"><div class="card-header fw-semibold">Caja cerrada</div><div class="card-body">
            <dl class="row mb-3">
              <dt class="col-7">Saldo esperado</dt><dd class="col-5 text-end">${soles(d.saldo_esperado)}</dd>
              <dt class="col-7">Dinero contado</dt><dd class="col-5 text-end">${soles(d.monto_contado)}</dd>
            </dl>
            <div class="alert alert-${clase} mb-3"><strong>${texto}:</strong> ${soles(Math.abs(dif))}</div>
            <button class="btn btn-primary w-100" id="btn-nueva">Abrir una nueva caja</button>
          </div></div>`;
        $("btn-nueva").addEventListener("click", cargar);
        cargarHistorial();
      } catch (err) { UI.error(err); }
    });
  }

  async function cargarHistorial() {
    try {
      const d = await API.get("/api/cajas/");
      $("historial").innerHTML = d.results.map((c) => `
        <tr><td>${c.id}</td><td>${esc(c.nombre)}</td><td>${esc(c.cajero_nombre)}</td>
        <td>${fecha(c.fecha_apertura)}</td><td>${fecha(c.fecha_cierre)}</td>
        <td class="text-end">${soles(c.saldo_inicial)}</td>
        <td class="text-end">${c.saldo_final === null ? "—" : soles(c.saldo_final)}</td>
        <td><span class="badge text-bg-${c.estado === "ABIERTA" ? "success" : "secondary"}">${esc(c.estado)}</span></td></tr>`).join("")
        || `<tr><td colspan="8" class="text-muted text-center">Aún no hay cajas.</td></tr>`;
    } catch (e) { UI.error(e); }
  }

  cargar();
})();
