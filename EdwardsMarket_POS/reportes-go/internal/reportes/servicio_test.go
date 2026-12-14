package reportes

import (
	"context"
	"errors"
	"sync/atomic"
	"testing"
	"time"
)

// repoFalso simula una base de datos lenta para medir la concurrencia.
type repoFalso struct {
	espera     time.Duration
	llamadas   atomic.Int32
	errStock   error
	huboCancel atomic.Bool
}

func (r *repoFalso) simular(ctx context.Context) error {
	r.llamadas.Add(1)
	select {
	case <-time.After(r.espera):
		return nil
	case <-ctx.Done():
		r.huboCancel.Store(true)
		return ctx.Err()
	}
}

func (r *repoFalso) Resumen(ctx context.Context, _ time.Time) (Resumen, error) {
	return Resumen{NumeroVentas: 3, TotalVendido: "30.00"}, r.simular(ctx)
}
func (r *repoFalso) PorMetodo(ctx context.Context, _ time.Time) ([]PorMetodo, error) {
	return []PorMetodo{{MetodoPago: "EFECTIVO", Cantidad: 3, Total: "30.00"}}, r.simular(ctx)
}
func (r *repoFalso) TopProductos(ctx context.Context, _ time.Time, _ int) ([]TopProducto, error) {
	return []TopProducto{{Producto: "Arroz", Unidades: 3, Monto: "14.40"}}, r.simular(ctx)
}
func (r *repoFalso) StockCritico(ctx context.Context, _ int) ([]StockCritico, error) {
	if r.errStock != nil {
		r.llamadas.Add(1)
		return nil, r.errStock // falla de inmediato, sin esperar
	}
	return []StockCritico{{Producto: "Jabón", StockActual: 3, StockMinimo: 5}}, r.simular(ctx)
}
func (r *repoFalso) VentasPorHora(ctx context.Context, _ time.Time) ([]PorHora, error) {
	return []PorHora{{Hora: 10, Ventas: 3, Total: "30.00"}}, r.simular(ctx)
}
func (r *repoFalso) VentasPorCajero(ctx context.Context, _ time.Time) ([]PorCajero, error) {
	return []PorCajero{{Cajero: "cajero1", Ventas: 3, Total: "30.00"}}, r.simular(ctx)
}

var dia = time.Date(2026, 12, 2, 0, 0, 0, 0, time.UTC)

func TestConsolidadoEjecutaLasConsultasEnParalelo(t *testing.T) {
	repo := &repoFalso{espera: 100 * time.Millisecond}
	servicio := NuevoServicio(repo, 0)

	inicio := time.Now()
	resultado, err := servicio.Consolidado(context.Background(), dia)
	duracion := time.Since(inicio)

	if err != nil {
		t.Fatal(err)
	}
	// En serie serían ~600 ms (6 × 100 ms); en paralelo ronda los 100 ms.
	if duracion > 350*time.Millisecond {
		t.Fatalf("tardó %v: las consultas no se ejecutaron en paralelo", duracion)
	}
	if got := repo.llamadas.Load(); got != consultasParalelas {
		t.Fatalf("consultas = %d, se esperaban %d", got, consultasParalelas)
	}
	if resultado.Resumen.NumeroVentas != 3 || len(resultado.TopProductos) != 1 || len(resultado.VentasPorHora) != 1 {
		t.Fatalf("resultado incompleto: %+v", resultado)
	}
	if resultado.Fecha != "2026-12-02" {
		t.Fatalf("fecha = %q", resultado.Fecha)
	}
}

func TestConsolidadoCancelaElRestoSiUnaConsultaFalla(t *testing.T) {
	esperado := errors.New("falló la consulta de stock")
	repo := &repoFalso{espera: 400 * time.Millisecond, errStock: esperado}
	servicio := NuevoServicio(repo, 0)

	inicio := time.Now()
	_, err := servicio.Consolidado(context.Background(), dia)
	duracion := time.Since(inicio)

	if !errors.Is(err, esperado) {
		t.Fatalf("error = %v, se esperaba el error real de la consulta", err)
	}
	if duracion > 250*time.Millisecond {
		t.Fatalf("tardó %v: no se canceló el resto de las consultas", duracion)
	}
	if !repo.huboCancel.Load() {
		t.Fatal("ninguna consulta recibió la cancelación del contexto")
	}
}

func TestConsolidadoUsaCacheEnLaSegundaLlamada(t *testing.T) {
	repo := &repoFalso{}
	servicio := NuevoServicio(repo, time.Minute)

	primera, err := servicio.Consolidado(context.Background(), dia)
	if err != nil || primera.Meta.DesdeCache {
		t.Fatalf("primera llamada: err=%v desdeCache=%v", err, primera.Meta.DesdeCache)
	}
	segunda, err := servicio.Consolidado(context.Background(), dia)
	if err != nil || !segunda.Meta.DesdeCache {
		t.Fatalf("segunda llamada: err=%v desdeCache=%v", err, segunda.Meta.DesdeCache)
	}
	if got := repo.llamadas.Load(); got != consultasParalelas {
		t.Fatalf("la base se consultó %d veces, se esperaban %d", got, consultasParalelas)
	}
}

func TestConsolidadoRespetaElContextoCancelado(t *testing.T) {
	repo := &repoFalso{espera: time.Second}
	servicio := NuevoServicio(repo, 0)
	ctx, cancelar := context.WithCancel(context.Background())
	cancelar()

	if _, err := servicio.Consolidado(ctx, dia); err == nil {
		t.Fatal("se esperaba un error con el contexto cancelado")
	}
}
