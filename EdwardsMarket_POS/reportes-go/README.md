# Servicio de reportes (Go)

Microservicio de solo lectura que arma el **reporte consolidado del día** de EdwardsMarket POS.

- **Concurrencia:** las 6 consultas (resumen, métodos de pago, top productos, stock crítico,
  ventas por hora y por cajero) corren cada una en su goroutine con `sync.WaitGroup`.
  Si una falla, el `context` cancela las demás.
- **Caché:** en memoria con TTL (15 s por defecto) protegida con `sync.RWMutex`.
- **Seguridad:** valida el mismo JWT que emite Django (HS256, `DJANGO_SECRET_KEY`) y solo
  deja pasar a los roles ADMIN y SUPERVISOR.
- **Arquitectura:** `reportes` (caso de uso) no conoce HTTP ni PostgreSQL; `repositorio` y
  `httpapi` son los adaptadores.

## Endpoints

| Método | Ruta | Acceso |
|---|---|---|
| GET | `/health` | Público |
| GET | `/reportes/consolidado?fecha=AAAA-MM-DD` | ADMIN, SUPERVISOR (`Authorization: Bearer <access>`) |

## Variables de entorno

`DJANGO_SECRET_KEY` (o `JWT_SECRET`), `POSTGRES_*` (o `DATABASE_URL`), `REPORTES_PORT` (8081),
`CORS_ORIGIN` (`*`), `CACHE_TTL_SEGUNDOS` (15; 0 desactiva la caché).

## Pruebas

```powershell
docker run --rm -v "${PWD}:/src" -w /src golang:1.23-bookworm sh -c "go mod tidy && go vet ./... && go test -race ./..."
```
