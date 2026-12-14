(() => {
  const s = API.sesion();
  if (s && s.usuario) location.href = s.usuario.rol === "CAJERO" ? "/pos/" : "/dashboard/";

  const form = document.getElementById("form-login");
  const aviso = document.getElementById("error");
  const boton = document.getElementById("btn-ingresar");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    aviso.classList.add("d-none");
    boton.disabled = true;
    try {
      const r = await fetch("/api/auth/login/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: document.getElementById("usuario").value.trim(),
          password: document.getElementById("clave").value,
        }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(r.status === 401 ? "Usuario o contraseña incorrectos." : "No se pudo iniciar sesión.");
      API.guardar({ access: d.access, refresh: d.refresh, usuario: d.usuario });
      location.href = d.usuario.rol === "CAJERO" ? "/pos/" : "/dashboard/";
    } catch (err) {
      aviso.textContent = err.message || "No se pudo conectar con el servidor.";
      aviso.classList.remove("d-none");
    } finally {
      boton.disabled = false;
    }
  });
})();
