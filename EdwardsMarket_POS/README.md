# EdwardsMarket POS

Sistema de punto de venta (POS) para un minimarket: ventas en mostrador, control de inventario,
apertura y cierre de caja, compras a proveedores y reportes.

**Proyecto final** del curso *Taller de Lenguajes de Programación* · Ingeniería de Sistemas ·
Universidad Señor de Sipán · Ciclo 2026-II.

**Autor:** Edward Daniel Zavala Salazar

## Tecnologías

| Capa | Tecnología |
|---|---|
| Backend | Python 3.12, Django 5.2, Django REST Framework, SimpleJWT, drf-spectacular (Swagger) |
| Base de datos | PostgreSQL 16 |
| Caché y tiempo real | Redis 7, Django Channels (WebSockets) |
| Servicio de reportes | Go 1.23 (`net/http`, goroutines, `context`, `sync`) |
| Frontend | Plantillas Django, Bootstrap 5, JavaScript, Chart.js |
| Despliegue | Docker y Docker Compose |
| Pruebas | `manage.py test` (Django), `coverage`, `go test -race` |

## Cómo ejecutarlo

Requisitos: **Docker Desktop** (con el motor en marcha) y **Git**.

```bash
git clone <URL-DEL-REPOSITORIO>
cd <carpeta-del-repositorio>
cp .env.example .env          # en Windows: copy .env.example .env
docker compose up --build
```

El primer arranque tarda unos minutos. Al terminar, la aplicación hace sola lo siguiente:
genera y aplica las migraciones, carga los datos de ejemplo, crea el administrador y arranca.

| Qué | Dirección |
|---|---|
| Aplicación web | http://localhost:8000/ |
| Documentación Swagger | http://localhost:8000/api/docs/ |
| Administración de Django | http://localhost:8000/admin/ |
| Servicio de reportes (Go) | http://localhost:8081/health |

### Usuarios de prueba

| Rol | Usuario | Contraseña |
|---|---|---|
| ADMIN | `admin` | `Admin12345!` (se define en `.env`) |
| SUPERVISOR | `supervisor1` | `supervisor123` |
| CAJERO | `cajero1` | `cajero123` |

> Son credenciales de demostración. En un despliegue real hay que cambiarlas y usar una
> `DJANGO_SECRET_KEY` propia.

### Comandos útiles

```bash
docker compose logs web --tail 50        # ver errores del backend
docker compose down                       # detener
docker compose down -v                    # detener y borrar la base de datos
docker compose exec web python manage.py probar_servicios   # recorrido de prueba de la lógica de negocio
```

## Roles y permisos

| Sección | ADMIN | SUPERVISOR | CAJERO |
|---|:---:|:---:|:---:|
| Vender, caja propia, productos (lectura) | ✔ | ✔ | ✔ |
| Ver todas las ventas y cajas | ✔ | ✔ | solo las suyas |
| Anular ventas, descuento manual | ✔ | ✔ | ✘ |
| Crear y editar productos, categorías, proveedores | ✔ | ✔ | ✘ |
| Reportes de ventas y stock crítico, kardex | ✔ | ✔ | ✘ |
| Compras y reporte de utilidad | ✔ | ✘ | ✘ |

El cajero tampoco ve el **costo** de los productos (revelaría el margen de utilidad).

## Arquitectura

```
Navegador ──HTTP/JWT──► Django (DRF)  ──► PostgreSQL
    │                      │  ▲
    │                      │  └── Redis: caché de búsquedas
    └──WebSocket──────────►│      Channels: alertas de stock en tiempo real
    │
    └──HTTP/JWT──► Servicio de reportes (Go) ──► PostgreSQL (solo lectura)
```

### Nivel 1 (obligatorio)

- **Service Layer:** `VentaService`, `CajaService`, `CompraService`, `InventarioService`,
  `ProductoService`, `ReporteService`. Las vistas solo reciben la petición, llaman al servicio y
  responden.
- **Excepciones de dominio** (`backend/utils/exceptions.py`): `CajaNoAbierta`, `ProductoSinStock`,
  `MargenInvalido`, `VentaYaAnulada`, etc. Un mixin en las vistas las convierte en respuestas HTTP
  específicas (404, 403, 409, 400 o 422).
- **Soft delete y auditoría:** `ModeloBase` (`creado_en`, `actualizado_en`, `creado_por`, `activo`)
  con el método `eliminar()`. Ningún registro se borra físicamente.
- **Docker Compose:** `docker compose up --build` levanta todo con un solo comando.

### Nivel 2 (patrones elegidos)

- **Strategy:** políticas de descuento intercambiables (`ventas/strategies.py`): ninguna, por
  volumen, por monto y manual.
- **Caché Redis:** búsqueda de productos con TTL de 1 hora e invalidación por versión. Se cachean los
  IDs; el stock se lee siempre fresco.
- **WebSockets (Channels):** cambios de stock y alertas en vivo en la pantalla de venta, el
  inventario y el panel. Autenticados con el mismo JWT.

### Servicio de reportes en Go

Microservicio de solo lectura (`reportes-go/`) que arma el reporte consolidado del día ejecutando
6 consultas en paralelo con goroutines. Si una falla, `context` cancela las demás. Tiene caché con
TTL protegida con `sync.RWMutex`, valida el mismo JWT que emite Django y apaga de forma ordenada.

### Nivel 3 (bonus)

No se implementó la arquitectura hexagonal completa. La lógica de negocio sí está separada de las
vistas (Service Layer) y las estrategias de descuento están en un módulo de Python puro.

## Reglas de negocio principales

- No se vende sin una **caja abierta** del cajero.
- No se vende más stock del disponible; el descuento de stock es atómico (`select_for_update`).
- El **precio de venta no puede ser menor al costo**.
- Los precios incluyen IGV (18%): `igv = total − total / 1.18`.
- Las ventas **no se eliminan**, solo se anulan con motivo obligatorio (el stock se repone).
- Solo el **efectivo** suma al saldo de la caja; Yape, Plin, tarjeta y transferencia no.
- Saldo de cierre = saldo inicial + ingresos − egresos; el cierre informa el sobrante o faltante.
- Al agotarse un producto o bajar del mínimo se genera una alerta (y se avisa por WebSocket).

## Endpoints principales

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/api/auth/login/` | Tokens JWT y datos del usuario |
| GET | `/api/productos/buscar/?q=` | Búsqueda por nombre o código de barra (con caché) |
| CRUD | `/api/productos/`, `/api/categorias/`, `/api/proveedores/` | Mantenimiento (soft delete) |
| POST | `/api/cajas/apertura/` | Abre la caja con el saldo inicial |
| POST | `/api/cajas/{id}/cierre/` | Cierra la caja y calcula la diferencia |
| POST | `/api/ventas/` | Registra la venta (stock, IGV, descuento y caja) |
| POST | `/api/ventas/previsualizar/` | Calcula el ticket sin guardar |
| POST | `/api/ventas/{id}/anular/` | Anula con motivo y repone stock |
| POST | `/api/compras/` | Entrada de mercadería (suma stock) |
| GET | `/api/reportes/ventas-del-dia/` | Total, métodos de pago y top 5 de productos |
| GET | `/api/reportes/stock-critico/` | Productos en el stock mínimo o por debajo |
| GET | `/api/reportes/utilidad/?periodo=` | Ingresos netos vs. costo (`hoy`, `semana`, `mes`, `anio`) |
| GET | `localhost:8081/reportes/consolidado` | Reporte consolidado (servicio en Go) |
| WS | `/ws/alertas-stock/?token=<access>` | Stock y alertas en tiempo real |

La lista completa y los esquemas están en **Swagger** (`/api/docs/`).

## Pruebas y cobertura

```bash
docker compose exec web python manage.py test                 # pruebas de Django
docker compose exec web coverage run manage.py test           # con cobertura
docker compose exec web coverage report                       # mínimo exigido: 60%
docker compose exec web coverage html                         # informe en backend/htmlcov/index.html

docker run --rm -v "$PWD/reportes-go:/src" -w /src golang:1.23-bookworm \
  sh -c "go mod tidy && go vet ./... && go test -race ./..."  # pruebas del servicio en Go
```

Las pruebas cubren los servicios (venta, caja, compra, inventario), la API completa, los
permisos de cada rol contra cada endpoint, las estrategias de descuento, la caché, los WebSockets
y el esquema de Swagger.

## Estructura del proyecto

```
.
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── config/          # settings, urls, asgi
│   ├── utils/           # ModeloBase, excepciones, permisos, mixins de la API
│   ├── usuarios/        # usuario con rol y login JWT
│   ├── inventario/      # productos, categorías, proveedores, kardex, alertas, WebSockets
│   ├── caja/            # apertura, movimientos y cierre
│   ├── ventas/          # ventas, estrategias de descuento y reportes
│   ├── compras/         # entrada de mercadería
│   └── frontend/        # páginas (plantillas + JavaScript que consume la API)
└── reportes-go/         # microservicio de reportes en Go
```

## Origen de la base de datos

El diseño parte del script `EdwardsMarket_POS.sql` (SQL Server). Las tablas se migraron a modelos de
Django sobre PostgreSQL, conservando las restricciones (stock ≥ 0, precio ≥ costo, motivo de
anulación obligatorio). Los *triggers* de SQL Server (descuento de stock, kardex y alertas) pasaron
a la capa de servicios, donde son más fáciles de probar y mantener.

## Problemas frecuentes

- **`failed to connect to the docker API`:** Docker Desktop no está abierto. Ábrelo y espera a que
  el motor esté en ejecución.
- **El puerto 8000 u 8081 está ocupado:** cierra el programa que lo usa o cambia el puerto en
  `docker-compose.yml`.
- **El WebSocket se desconecta:** el token expiró (duran 8 horas); vuelve a iniciar sesión.
- **Quiero empezar de cero:** `docker compose down -v` y luego `docker compose up --build`.
