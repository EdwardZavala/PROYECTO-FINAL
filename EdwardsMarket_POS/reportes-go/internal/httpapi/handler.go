// Package httpapi expone el caso de uso por HTTP: rutas, autenticación JWT,
// CORS y registro de peticiones. Usa solo la biblioteca estándar.
package httpapi

import (
	"context"
	"encoding/json"
	"errors"
	"log/slog"
	"net/http"
	"slices"
	"strings"
	"time"

	"edwardsmarket/reportes/internal/auth"
	"edwardsmarket/reportes/internal/reportes"
)

type ServicioReportes interface {
	Consolidado(ctx context.Context, fecha time.Time) (reportes.Consolidado, error)
}

type Validador interface {
	Validar(token string) (auth.Claims, error)
}

type Servidor struct {
	servicio   ServicioReportes
	validador  Validador
	origenCORS string
	log        *slog.Logger
}

// Perú no usa horario de verano: un huso fijo UTC-5 evita depender de tzdata.
var zonaLima = time.FixedZone("America/Lima", -5*60*60)

func NuevoServidor(servicio ServicioReportes, validador Validador, origenCORS string, log *slog.Logger) *Servidor {
	return &Servidor{servicio: servicio, validador: validador, origenCORS: origenCORS, log: log}
}

func (s *Servidor) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", s.salud)
	mux.Handle("GET /reportes/consolidado",
		s.exigirRol(http.HandlerFunc(s.consolidado), "ADMIN", "SUPERVISOR"))
	return s.cors(s.registrar(mux))
}

func (s *Servidor) salud(w http.ResponseWriter, _ *http.Request) {
	responderJSON(w, http.StatusOK, map[string]string{"estado": "ok"})
}

func (s *Servidor) consolidado(w http.ResponseWriter, r *http.Request) {
	fecha := time.Now().In(zonaLima)
	if texto := r.URL.Query().Get("fecha"); texto != "" {
		f, err := time.Parse("2006-01-02", texto)
		if err != nil {
			responderError(w, http.StatusBadRequest, "Fecha inválida. Use el formato AAAA-MM-DD.")
			return
		}
		fecha = f
	}

	ctx, cancelar := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancelar()

	resultado, err := s.servicio.Consolidado(ctx, fecha)
	if err != nil {
		s.log.Error("no se pudo armar el consolidado", "error", err)
		estado := http.StatusInternalServerError
		if errors.Is(err, context.DeadlineExceeded) {
			estado = http.StatusGatewayTimeout
		}
		responderError(w, estado, "No se pudo generar el reporte.")
		return
	}
	responderJSON(w, http.StatusOK, resultado)
}

// exigirRol valida el JWT (el mismo que emite Django) y comprueba el rol.
func (s *Servidor) exigirRol(siguiente http.Handler, roles ...string) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		token, ok := strings.CutPrefix(r.Header.Get("Authorization"), "Bearer ")
		if !ok || token == "" {
			responderError(w, http.StatusUnauthorized, "Falta el token de autenticación.")
			return
		}
		claims, err := s.validador.Validar(token)
		if err != nil {
			responderError(w, http.StatusUnauthorized, "Token inválido o expirado.")
			return
		}
		if !slices.Contains(roles, claims.Rol) {
			responderError(w, http.StatusForbidden, "Acceso restringido a: "+strings.Join(roles, ", ")+".")
			return
		}
		siguiente.ServeHTTP(w, r)
	})
}

func (s *Servidor) cors(siguiente http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Access-Control-Allow-Origin", s.origenCORS)
		w.Header().Set("Access-Control-Allow-Headers", "Authorization, Content-Type")
		w.Header().Set("Access-Control-Allow-Methods", "GET, OPTIONS")
		if r.Method == http.MethodOptions {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		siguiente.ServeHTTP(w, r)
	})
}

type capturaEstado struct {
	http.ResponseWriter
	estado int
}

func (c *capturaEstado) WriteHeader(estado int) {
	c.estado = estado
	c.ResponseWriter.WriteHeader(estado)
}

func (s *Servidor) registrar(siguiente http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		inicio := time.Now()
		captura := &capturaEstado{ResponseWriter: w, estado: http.StatusOK}
		siguiente.ServeHTTP(captura, r)
		s.log.Info("petición",
			"metodo", r.Method, "ruta", r.URL.Path,
			"estado", captura.estado, "duracion_ms", time.Since(inicio).Milliseconds())
	})
}

func responderJSON(w http.ResponseWriter, estado int, cuerpo any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(estado)
	_ = json.NewEncoder(w).Encode(cuerpo)
}

func responderError(w http.ResponseWriter, estado int, mensaje string) {
	responderJSON(w, estado, map[string]string{"error": mensaje})
}
