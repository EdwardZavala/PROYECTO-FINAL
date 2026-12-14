package reportes

import (
	"context"
	"sync"
	"time"
)

const (
	consultasParalelas = 6
	limiteTop          = 5
	limiteStock        = 10
)

type Servicio struct {
	repo  Repositorio
	cache *Cache[Consolidado]
}

func NuevoServicio(repo Repositorio, ttl time.Duration) *Servicio {
	return &Servicio{repo: repo, cache: NuevaCache[Consolidado](ttl)}
}

// Consolidado arma el reporte del día ejecutando las 6 consultas en paralelo,
// cada una en su goroutine. Si una falla, se cancela el resto con el context.
func (s *Servicio) Consolidado(ctx context.Context, fecha time.Time) (Consolidado, error) {
	clave := fecha.Format("2006-01-02")
	if guardado, ok := s.cache.Obtener(clave); ok {
		guardado.Meta.DesdeCache = true // es una copia: la caché no se modifica
		return guardado, nil
	}

	inicio := time.Now()
	resultado, err := s.calcular(ctx, fecha)
	if err != nil {
		return Consolidado{}, err
	}
	resultado.Meta = Meta{
		DuracionMS:         float64(time.Since(inicio).Microseconds()) / 1000,
		ConsultasParalelas: consultasParalelas,
	}
	s.cache.Guardar(clave, resultado)
	return resultado, nil
}

func (s *Servicio) calcular(ctx context.Context, fecha time.Time) (Consolidado, error) {
	ctx, cancelar := context.WithCancel(ctx)
	defer cancelar()

	r := Consolidado{Fecha: fecha.Format("2006-01-02")}

	// Cada tarea escribe en un campo distinto de r: no hay condición de carrera.
	tareas := []func(context.Context) error{
		func(c context.Context) (err error) { r.Resumen, err = s.repo.Resumen(c, fecha); return },
		func(c context.Context) (err error) { r.PorMetodo, err = s.repo.PorMetodo(c, fecha); return },
		func(c context.Context) (err error) { r.TopProductos, err = s.repo.TopProductos(c, fecha, limiteTop); return },
		func(c context.Context) (err error) { r.StockCritico, err = s.repo.StockCritico(c, limiteStock); return },
		func(c context.Context) (err error) { r.VentasPorHora, err = s.repo.VentasPorHora(c, fecha); return },
		func(c context.Context) (err error) { r.VentasPorCajero, err = s.repo.VentasPorCajero(c, fecha); return },
	}

	errores := make(chan error, len(tareas))
	var espera sync.WaitGroup
	for _, tarea := range tareas {
		espera.Add(1)
		go func() {
			defer espera.Done()
			if err := tarea(ctx); err != nil {
				errores <- err // primero se informa el error real...
				cancelar()     // ...y luego se cancelan las demás consultas
			}
		}()
	}
	espera.Wait()
	close(errores)

	if err := <-errores; err != nil { // el primero en llegar; nil si el canal está vacío
		return Consolidado{}, err
	}
	return r, nil
}
