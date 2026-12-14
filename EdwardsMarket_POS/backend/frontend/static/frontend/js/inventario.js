(() => {
  if (!UI.iniciar()) return;
  const { esc, soles } = UI;
  const $ = (id) => document.getElementById(id);
  const rol = API.sesion().usuario.rol;
  const puedeEscribir = rol === "ADMIN" || rol === "SUPERVISOR";
  const TAM_PAGINA = 20;

  let pagina = 1, total = 0, enBusqueda = false;
  let productos = [];
  let editandoId = null;
  const modal = new bootstrap.Modal($("modal-producto"));

  if (puedeEscribir) $("acciones-escritura").hidden = false;
  else document.querySelectorAll(".col-acciones, .col-costo").forEach((el) => el.remove());

  /* ---------- Categorías ---------- */
  async function cargarCategorias() {
    try {
      const d = await API.get("/api/categorias/");
      const opciones = d.results.map((c) => `<option value="${c.id}">${esc(c.nombre)}</option>`).join("");
      const actual = $("filtro-cat").value;
      $("filtro-cat").innerHTML = `<option value="">Todas las categorías</option>` + opciones;
      $("filtro-cat").value = actual;
      $("p-categoria").innerHTML = opciones;
    } catch (e) { UI.error(e); }
  }

  /* ---------- Tabla ---------- */
  async function cargar() {
    const q = $("filtro-q").value.trim();
    const cat = $("filtro-cat").value;
    try {
      if (q) {
        enBusqueda = true;
        productos = (await API.get("/api/productos/buscar/?q=" + encodeURIComponent(q)))
          .filter((p) => !cat || String(p.categoria) === cat);
        total = productos.length;
      } else {
        enBusqueda = false;
        const d = await API.get(`/api/productos/?page=${pagina}` + (cat ? `&categoria=${cat}` : ""));
        productos = d.results;
        total = d.count;
      }
      pintar();
    } catch (e) { UI.error(e); }
  }

  function filaHTML(p) {
    const critico = p.stock_estado !== "DISPONIBLE";
    return `<tr data-id="${p.id}" class="${critico ? "table-danger" : ""}">
      <td>${esc(p.codigo_barra)}</td><td>${esc(p.nombre)}</td><td>${esc(p.categoria_nombre)}</td>
      <td class="text-end">${soles(p.precio_venta)}</td>
      ${puedeEscribir ? `<td class="text-end">${p.costo === undefined ? "—" : soles(p.costo)}</td>` : ""}
      <td class="text-end fw-bold">${p.stock_actual}</td><td class="text-end">${p.stock_minimo}</td>
      <td>${UI.badgeStock(p.stock_estado)}</td>
      ${puedeEscribir ? `<td class="text-nowrap">
        <button class="btn btn-sm btn-outline-primary btn-editar"><i class="bi bi-pencil"></i></button>
        <button class="btn btn-sm btn-outline-danger btn-eliminar"><i class="bi bi-trash"></i></button></td>` : ""}
    </tr>`;
  }

  function pintar() {
    const columnas = puedeEscribir ? 9 : 7;
    $("tabla").innerHTML = productos.map(filaHTML).join("")
      || `<tr><td colspan="${columnas}" class="text-center text-muted">Sin productos.</td></tr>`;
    const paginas = Math.max(1, Math.ceil(total / TAM_PAGINA));
    $("paginacion").style.visibility = enBusqueda ? "hidden" : "visible";
    $("info-pagina").textContent = `Página ${pagina} de ${paginas} · ${total} productos`;
    $("btn-ant").disabled = pagina <= 1;
    $("btn-sig").disabled = pagina >= paginas;
  }

  $("btn-ant").addEventListener("click", () => { pagina -= 1; cargar(); });
  $("btn-sig").addEventListener("click", () => { pagina += 1; cargar(); });
  $("filtro-q").addEventListener("input", UI.debounce(() => { pagina = 1; cargar(); }, 300));
  $("filtro-cat").addEventListener("change", () => { pagina = 1; cargar(); });

  /* ---------- Crear / editar / eliminar ---------- */
  function abrirModal(p) {
    editandoId = p ? p.id : null;
    $("modal-titulo").textContent = p ? "Editar producto" : "Nuevo producto";
    $("p-codigo").value = p ? p.codigo_barra : "";
    $("p-nombre").value = p ? p.nombre : "";
    if (p) $("p-categoria").value = p.categoria;
    $("p-precio").value = p ? p.precio_venta : "";
    $("p-costo").value = p && p.costo !== undefined ? p.costo : "";
    $("p-stock").value = p ? p.stock_actual : 0;
    $("p-stock").disabled = !!p;
    $("p-minimo").value = p ? p.stock_minimo : 5;
    $("p-unidad").value = p ? p.unidad : "UNIDAD";
    $("nota-stock").hidden = !p;
    modal.show();
  }

  $("btn-nuevo").addEventListener("click", () => abrirModal(null));
  $("btn-nueva-cat").addEventListener("click", async () => {
    const nombre = prompt("Nombre de la nueva categoría:");
    if (!nombre || !nombre.trim()) return;
    try { await API.post("/api/categorias/", { nombre: nombre.trim() }); UI.toast("Categoría creada."); cargarCategorias(); }
    catch (e) { UI.error(e); }
  });

  $("tabla").addEventListener("click", async (e) => {
    const fila = e.target.closest("tr");
    if (!fila) return;
    const p = productos.find((x) => x.id === Number(fila.dataset.id));
    if (!p) return;
    if (e.target.closest(".btn-editar")) abrirModal(p);
    if (e.target.closest(".btn-eliminar") && confirm(`¿Eliminar "${p.nombre}"? (se desactiva, no se borra del historial)`)) {
      try { await API.borrar(`/api/productos/${p.id}/`); UI.toast("Producto eliminado."); cargar(); }
      catch (err) { UI.error(err); }
    }
  });

  $("form-producto").addEventListener("submit", async (e) => {
    e.preventDefault();
    const datos = {
      codigo_barra: $("p-codigo").value.trim(), nombre: $("p-nombre").value.trim(),
      categoria: Number($("p-categoria").value), precio_venta: $("p-precio").value, costo: $("p-costo").value,
      stock_minimo: Number($("p-minimo").value), unidad: $("p-unidad").value.trim() || "UNIDAD",
    };
    try {
      if (editandoId) await API.patch(`/api/productos/${editandoId}/`, datos);
      else await API.post("/api/productos/", { ...datos, stock_actual: Number($("p-stock").value || 0) });
      modal.hide();
      UI.toast(editandoId ? "Producto actualizado." : "Producto creado.");
      cargar();
    } catch (err) { UI.error(err); }
  });

  /* ---------- Alertas ---------- */
  async function cargarAlertas() {
    try {
      const d = await API.get("/api/notificaciones/?leida=false");
      $("alertas").innerHTML = d.results.map((n) => `
        <li class="list-group-item d-flex justify-content-between align-items-center">
          <span><span class="badge text-bg-${n.tipo_alerta === "SIN_STOCK" ? "danger" : "warning"} me-2">${n.tipo_alerta === "SIN_STOCK" ? "AGOTADO" : "STOCK BAJO"}</span>${esc(n.mensaje)}</span>
          <button class="btn btn-sm btn-outline-secondary" data-leer="${n.id}">Marcar leída</button></li>`).join("")
        || `<li class="list-group-item text-muted">No hay alertas pendientes.</li>`;
    } catch (e) { UI.error(e); }
  }
  $("alertas").addEventListener("click", async (e) => {
    const id = e.target.dataset.leer;
    if (!id) return;
    try { await API.post(`/api/notificaciones/${id}/leer/`); cargarAlertas(); } catch (err) { UI.error(err); }
  });

  /* ---------- Tiempo real ---------- */
  UI.tiempoReal((ev) => {
    if (ev.tipo === "stock_actualizado") {
      const p = productos.find((x) => x.id === ev.producto_id);
      if (!p) return;
      p.stock_actual = ev.stock_actual;
      p.stock_estado = ev.stock_estado;
      const fila = document.querySelector(`tr[data-id="${p.id}"]`);
      if (fila) { fila.outerHTML = filaHTML(p); document.querySelector(`tr[data-id="${p.id}"]`).classList.add("fila-resaltada"); }
    }
    if (ev.tipo === "alerta_stock") cargarAlertas();
  });

  cargarCategorias().then(cargar);
  cargarAlertas();
})();
