// Package repositorio implementa reportes.Repositorio sobre PostgreSQL.
// Solo lee: las tablas las crea y modifica Django.
package repositorio

import (
	"context"
	"database/sql"
	"time"

	_ "github.com/jackc/pgx/v5/stdlib" // driver "pgx" para database/sql

	"edwardsmarket/reportes/internal/reportes"
)

// Las fechas se interpretan en hora de Lima (los datos se guardan en UTC).

var _ reportes.Repositorio = (*Postgres)(nil)

type Postgres struct{ db *sql.DB }

func NuevoPostgres(db *sql.DB) *Postgres { return &Postgres{db: db} }

func formato(f time.Time) string { return f.Format("2006-01-02") }

func (p *Postgres) Resumen(ctx context.Context, fecha time.Time) (reportes.Resumen, error) {
	var r reportes.Resumen
	err := p.db.QueryRowContext(ctx, `
		SELECT COALESCE(SUM(total), 0)::text, COUNT(*), COALESCE(SUM(igv), 0)::text, COALESCE(SUM(descuento), 0)::text
		FROM ventas_venta
		WHERE activo AND estado = 'COMPLETADA'
		  AND (creado_en AT TIME ZONE 'America/Lima')::date = $1::date`,
		formato(fecha)).Scan(&r.TotalVendido, &r.NumeroVentas, &r.IGV, &r.Descuentos)
	return r, err
}

func (p *Postgres) PorMetodo(ctx context.Context, fecha time.Time) ([]reportes.PorMetodo, error) {
	filas, err := p.db.QueryContext(ctx, `
		SELECT metodo_pago, COUNT(*), SUM(total)::text
		FROM ventas_venta
		WHERE activo AND estado = 'COMPLETADA'
		  AND (creado_en AT TIME ZONE 'America/Lima')::date = $1::date
		GROUP BY metodo_pago ORDER BY SUM(total) DESC`, formato(fecha))
	if err != nil {
		return nil, err
	}
	defer filas.Close()

	resultado := make([]reportes.PorMetodo, 0)
	for filas.Next() {
		var m reportes.PorMetodo
		if err := filas.Scan(&m.MetodoPago, &m.Cantidad, &m.Total); err != nil {
			return nil, err
		}
		resultado = append(resultado, m)
	}
	return resultado, filas.Err()
}

func (p *Postgres) TopProductos(ctx context.Context, fecha time.Time, limite int) ([]reportes.TopProducto, error) {
	filas, err := p.db.QueryContext(ctx, `
		SELECT pr.nombre, SUM(d.cantidad)::int, SUM(d.subtotal)::text
		FROM ventas_detalleventa d
		JOIN ventas_venta v ON v.id = d.venta_id
		JOIN inventario_producto pr ON pr.id = d.producto_id
		WHERE v.activo AND v.estado = 'COMPLETADA'
		  AND (v.creado_en AT TIME ZONE 'America/Lima')::date = $1::date
		GROUP BY pr.nombre
		ORDER BY SUM(d.cantidad) DESC, pr.nombre
		LIMIT $2`, formato(fecha), limite)
	if err != nil {
		return nil, err
	}
	defer filas.Close()

	resultado := make([]reportes.TopProducto, 0)
	for filas.Next() {
		var t reportes.TopProducto
		if err := filas.Scan(&t.Producto, &t.Unidades, &t.Monto); err != nil {
			return nil, err
		}
		resultado = append(resultado, t)
	}
	return resultado, filas.Err()
}

func (p *Postgres) StockCritico(ctx context.Context, limite int) ([]reportes.StockCritico, error) {
	filas, err := p.db.QueryContext(ctx, `
		SELECT pr.nombre, c.nombre, pr.stock_actual, pr.stock_minimo
		FROM inventario_producto pr
		JOIN inventario_categoria c ON c.id = pr.categoria_id
		WHERE pr.activo AND pr.stock_actual <= pr.stock_minimo
		ORDER BY pr.stock_actual, pr.nombre
		LIMIT $1`, limite)
	if err != nil {
		return nil, err
	}
	defer filas.Close()

	resultado := make([]reportes.StockCritico, 0)
	for filas.Next() {
		var s reportes.StockCritico
		if err := filas.Scan(&s.Producto, &s.Categoria, &s.StockActual, &s.StockMinimo); err != nil {
			return nil, err
		}
		resultado = append(resultado, s)
	}
	return resultado, filas.Err()
}

func (p *Postgres) VentasPorHora(ctx context.Context, fecha time.Time) ([]reportes.PorHora, error) {
	filas, err := p.db.QueryContext(ctx, `
		SELECT EXTRACT(HOUR FROM creado_en AT TIME ZONE 'America/Lima')::int AS hora, COUNT(*), SUM(total)::text
		FROM ventas_venta
		WHERE activo AND estado = 'COMPLETADA'
		  AND (creado_en AT TIME ZONE 'America/Lima')::date = $1::date
		GROUP BY hora ORDER BY hora`, formato(fecha))
	if err != nil {
		return nil, err
	}
	defer filas.Close()

	resultado := make([]reportes.PorHora, 0)
	for filas.Next() {
		var h reportes.PorHora
		if err := filas.Scan(&h.Hora, &h.Ventas, &h.Total); err != nil {
			return nil, err
		}
		resultado = append(resultado, h)
	}
	return resultado, filas.Err()
}

func (p *Postgres) VentasPorCajero(ctx context.Context, fecha time.Time) ([]reportes.PorCajero, error) {
	filas, err := p.db.QueryContext(ctx, `
		SELECT u.username, COUNT(*), SUM(v.total)::text
		FROM ventas_venta v
		JOIN usuarios_usuario u ON u.id = v.cajero_id
		WHERE v.activo AND v.estado = 'COMPLETADA'
		  AND (v.creado_en AT TIME ZONE 'America/Lima')::date = $1::date
		GROUP BY u.username ORDER BY SUM(v.total) DESC`, formato(fecha))
	if err != nil {
		return nil, err
	}
	defer filas.Close()

	resultado := make([]reportes.PorCajero, 0)
	for filas.Next() {
		var c reportes.PorCajero
		if err := filas.Scan(&c.Cajero, &c.Ventas, &c.Total); err != nil {
			return nil, err
		}
		resultado = append(resultado, c)
	}
	return resultado, filas.Err()
}
