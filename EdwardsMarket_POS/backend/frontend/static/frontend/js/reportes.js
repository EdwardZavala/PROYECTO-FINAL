(() => {
  if (!UI.iniciar()) return;
  const { esc, soles } = UI;
  const $ = (id) => document.getElementById(id);
  const rol = API.sesion().usuario.rol;
  const graficos = {};

  if (rol !== "ADMIN") { $("li-utilidad").remove(); $("tab-utilidad").remove(); }

  const tarjeta = (titulo, valor, clase = "") => `
    <div class="col-6 col-lg-3"><div class="card tarjeta-dato h-100"><div class="card-body">
      <div class="text-muted small">${titulo}</div><div class="valor ${clase}">${valor}</div></div></div></div>`;

  function dibujar(id, config) {
    if (graficos[id]) graficos[id].destroy();
    graficos[id] = new Chart($(id), config);
  }

  /* ---------- Ventas del día ---------- */
  async function ventasDia() {
    const f = $("dia-fecha").value;
    try {
      const d = await API.get("/api/reportes/ventas-del-dia/" + (f ? `?fecha=${f}` : ""));
      $("dia-fecha").value = d.fecha;
      $("dia-tarjetas").innerHTML =
        tarjeta("Total vendido", soles(d.total_vendido), "text-success") + tarjeta("N.º de ventas", d.numero_ventas) +
        tarjeta("IGV", soles(d.igv)) + tarjeta("Descuentos", soles(d.descuentos));
      $("dia-metodos").innerHTML = d.por_metodo_pago.map((m) => `<tr><td>${esc(m.metodo_pago)}</td>
        <td class="text-end">${m.cantidad}</td><td class="text-end">${soles(m.total)}</td></tr>`).join("")
        || `<tr><td colspan="3" class="text-center text-muted">Sin ventas en la fecha.</td></tr>`;
      dibujar("grafico-top", {
        type: "bar",
        data: { labels: d.top_productos.map((p) => p.producto__nombre),
          datasets: [{ label: "Unidades vendidas", data: d.top_productos.map((p) => p.unidades), backgroundColor: "#0d6efd" }] },
        options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
      });
    } catch (e) { UI.error(e); }
  }
  $("dia-ver").addEventListener("click", ventasDia);

  /* ---------- Utilidad (solo ADMIN) ---------- */
  async function utilidad() {
    try {
      const d = await API.get("/api/reportes/utilidad/?periodo=" + $("ut-periodo").value);
      const util = Number(d.utilidad);
      $("ut-tarjetas").innerHTML =
        tarjeta("Ventas brutas", soles(d.ventas_brutas)) + tarjeta("Ingresos netos (sin IGV)", soles(d.ingresos_netos)) +
        tarjeta("Costo de lo vendido", soles(d.costo_ventas)) +
        tarjeta("Utilidad", soles(d.utilidad), util >= 0 ? "text-success" : "text-danger");
      dibujar("grafico-utilidad", {
        type: "bar",
        data: { labels: d.por_dia.map((x) => x.fecha), datasets: [
          { label: "Ingresos netos", data: d.por_dia.map((x) => Number(x.ingresos)), backgroundColor: "#198754" },
          { label: "Costo", data: d.por_dia.map((x) => Number(x.costo)), backgroundColor: "#dc3545" }] },
        options: { scales: { y: { beginAtZero: true } } },
      });
    } catch (e) { UI.error(e); }
  }
  if (rol === "ADMIN") $("ut-ver").addEventListener("click", utilidad);

  /* ---------- Stock crítico ---------- */
  async function stockCritico() {
    try {
      const lista = await API.get("/api/reportes/stock-critico/");
      $("stock-tabla").innerHTML = lista.map((p) => `<tr class="table-danger"><td>${esc(p.nombre)}</td><td>${esc(p.categoria_nombre)}</td>
        <td class="text-end fw-bold">${p.stock_actual}</td><td class="text-end">${p.stock_minimo}</td><td>${UI.badgeStock(p.stock_estado)}</td></tr>`).join("")
        || `<tr><td colspan="5" class="text-center text-muted">Ningún producto bajo el mínimo.</td></tr>`;
    } catch (e) { UI.error(e); }
  }

  /* ---------- Consolidado: microservicio en Go (puerto 8081) ---------- */
  const URL_GO = window.URL_REPORTES_GO || `${location.protocol}//${location.hostname}:8081`;

  async function pedirGo(ruta, reintentar = true) {
    const r = await fetch(URL_GO + ruta, { headers: { Authorization: "Bearer " + API.sesion().access } });
    if (r.status === 401 && reintentar && (await API.refrescar())) return pedirGo(ruta, false);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || "Error en el servicio de reportes.");
    return d;
  }

  async function consolidadoGo() {
    const f = $("go-fecha").value;
    $("go-meta").textContent = "Consultando…";
    try {
      const d = await pedirGo("/reportes/consolidado" + (f ? `?fecha=${f}` : ""));
      $("go-fecha").value = d.fecha;
      $("go-tarjetas").innerHTML =
        tarjeta("Total vendido", soles(d.resumen.total_vendido), "text-success") + tarjeta("N.º de ventas", d.resumen.numero_ventas) +
        tarjeta("IGV", soles(d.resumen.igv)) + tarjeta("Descuentos", soles(d.resumen.descuentos));
      $("go-cajeros").innerHTML = d.ventas_por_cajero.map((c) => `<tr><td>${esc(c.cajero)}</td>
        <td class="text-end">${c.ventas}</td><td class="text-end">${soles(c.total)}</td></tr>`).join("")
        || `<tr><td colspan="3" class="text-center text-muted">Sin ventas en la fecha.</td></tr>`;
      dibujar("grafico-hora", {
        type: "bar",
        data: { labels: d.ventas_por_hora.map((h) => `${String(h.hora).padStart(2, "0")}:00`),
          datasets: [{ label: "Total vendido (S/)", data: d.ventas_por_hora.map((h) => Number(h.total)), backgroundColor: "#6f42c1" }] },
        options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } },
      });
      const m = d.meta;
      $("go-meta").textContent = `${m.consultas_paralelas} consultas en paralelo · cálculo ${m.duracion_ms.toFixed(1)} ms · ${m.desde_cache ? "desde caché" : "recién calculado"}`;
    } catch (e) {
      $("go-meta").textContent = "";
      UI.toast(e instanceof TypeError
        ? "El servicio de reportes en Go no responde. ¿Está corriendo (docker compose up -d reportes)?"
        : e.message, "danger");
    }
  }
  $("go-ver").addEventListener("click", consolidadoGo);
  document.querySelector('[data-bs-target="#tab-go"]').addEventListener("shown.bs.tab", consolidadoGo);

  ventasDia();
  stockCritico();
  if (rol === "ADMIN") utilidad();
})();
