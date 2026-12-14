// Package reportes contiene el caso de uso del reporte consolidado.
// No conoce HTTP ni PostgreSQL: solo la interfaz Repositorio.
package reportes

import (
	"context"
	"time"
)

type Resumen struct {
	TotalVendido string `json:"total_vendido"`
	NumeroVentas int    `json:"numero_ventas"`
	IGV          string `json:"igv"`
	Descuentos   string `json:"descuentos"`
}

type PorMetodo struct {
	MetodoPago string `json:"metodo_pago"`
	Cantidad   int    `json:"cantidad"`
	Total      string `json:"total"`
}

type TopProducto struct {
	Producto string `json:"producto"`
	Unidades int    `json:"unidades"`
	Monto    string `json:"monto"`
}

type StockCritico struct {
	Producto    string `json:"producto"`
	Categoria   string `json:"categoria"`
	StockActual int    `json:"stock_actual"`
	StockMinimo int    `json:"stock_minimo"`
}

type PorHora struct {
	Hora   int    `json:"hora"`
	Ventas int    `json:"ventas"`
	Total  string `json:"total"`
}

type PorCajero struct {
	Cajero string `json:"cajero"`
	Ventas int    `json:"ventas"`
	Total  string `json:"total"`
}

type Meta struct {
	DuracionMS         float64 `json:"duracion_ms"`
	ConsultasParalelas int     `json:"consultas_paralelas"`
	DesdeCache         bool    `json:"desde_cache"`
}

type Consolidado struct {
	Fecha           string         `json:"fecha"`
	Resumen         Resumen        `json:"resumen"`
	PorMetodo       []PorMetodo    `json:"por_metodo_pago"`
	TopProductos    []TopProducto  `json:"top_productos"`
	StockCritico    []StockCritico `json:"stock_critico"`
	VentasPorHora   []PorHora      `json:"ventas_por_hora"`
	VentasPorCajero []PorCajero    `json:"ventas_por_cajero"`
	Meta            Meta           `json:"meta"`
}

// Repositorio es el puerto de salida: lo implementa PostgreSQL en producción
// y un repositorio falso en las pruebas.
type Repositorio interface {
	Resumen(ctx context.Context, fecha time.Time) (Resumen, error)
	PorMetodo(ctx context.Context, fecha time.Time) ([]PorMetodo, error)
	TopProductos(ctx context.Context, fecha time.Time, limite int) ([]TopProducto, error)
	StockCritico(ctx context.Context, limite int) ([]StockCritico, error)
	VentasPorHora(ctx context.Context, fecha time.Time) ([]PorHora, error)
	VentasPorCajero(ctx context.Context, fecha time.Time) ([]PorCajero, error)
}
