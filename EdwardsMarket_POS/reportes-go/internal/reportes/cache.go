package reportes

import (
	"sync"
	"time"
)

type entrada[T any] struct {
	valor   T
	expiraA time.Time
}

// Cache en memoria con vencimiento (TTL), segura para uso concurrente.
// Muchas goroutines leen a la vez (RLock); solo guardar bloquea (Lock).
type Cache[T any] struct {
	mu    sync.RWMutex
	ttl   time.Duration
	ahora func() time.Time
	datos map[string]entrada[T]
}

func NuevaCache[T any](ttl time.Duration) *Cache[T] {
	return &Cache[T]{ttl: ttl, ahora: time.Now, datos: make(map[string]entrada[T])}
}

func (c *Cache[T]) Obtener(clave string) (T, bool) {
	c.mu.RLock()
	e, ok := c.datos[clave]
	c.mu.RUnlock()
	if !ok || !c.ahora().Before(e.expiraA) {
		var cero T
		return cero, false
	}
	return e.valor, true
}

func (c *Cache[T]) Guardar(clave string, valor T) {
	if c.ttl <= 0 {
		return // TTL 0 = caché desactivada
	}
	c.mu.Lock()
	c.datos[clave] = entrada[T]{valor: valor, expiraA: c.ahora().Add(c.ttl)}
	c.mu.Unlock()
}
