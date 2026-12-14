package reportes

import (
	"strconv"
	"sync"
	"testing"
	"time"
)

func TestCacheVenceDespuesDelTTL(t *testing.T) {
	ahora := time.Date(2026, 12, 2, 10, 0, 0, 0, time.UTC)
	c := NuevaCache[string](time.Minute)
	c.ahora = func() time.Time { return ahora }

	c.Guardar("a", "uno")
	if v, ok := c.Obtener("a"); !ok || v != "uno" {
		t.Fatalf("se esperaba un acierto, obtuve (%q, %v)", v, ok)
	}

	ahora = ahora.Add(61 * time.Second)
	if _, ok := c.Obtener("a"); ok {
		t.Fatal("la entrada debió vencer")
	}
}

func TestCacheConTTLCeroNoGuarda(t *testing.T) {
	c := NuevaCache[int](0)
	c.Guardar("x", 1)
	if _, ok := c.Obtener("x"); ok {
		t.Fatal("con TTL 0 la caché debe estar desactivada")
	}
}

// Se ejecuta con `go test -race`: detecta accesos concurrentes mal protegidos.
func TestCacheEsSeguraConGoroutines(t *testing.T) {
	c := NuevaCache[int](time.Minute)
	var espera sync.WaitGroup
	for i := 0; i < 50; i++ {
		espera.Add(1)
		go func() {
			defer espera.Done()
			clave := strconv.Itoa(i % 5)
			c.Guardar(clave, i)
			c.Obtener(clave)
		}()
	}
	espera.Wait()
}
