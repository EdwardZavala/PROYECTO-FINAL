package httpapi

import (
	"context"
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"edwardsmarket/reportes/internal/auth"
	"edwardsmarket/reportes/internal/reportes"
)

type servicioFalso struct{ llamadas int }

func (f *servicioFalso) Consolidado(_ context.Context, fecha time.Time) (reportes.Consolidado, error) {
	f.llamadas++
	return reportes.Consolidado{Fecha: fecha.Format("2006-01-02")}, nil
}

type validadorFalso struct{}

func (validadorFalso) Validar(token string) (auth.Claims, error) {
	switch token {
	case "admin":
		return auth.Claims{Rol: "ADMIN"}, nil
	case "supervisor":
		return auth.Claims{Rol: "SUPERVISOR"}, nil
	case "cajero":
		return auth.Claims{Rol: "CAJERO"}, nil
	}
	return auth.Claims{}, auth.ErrTokenInvalido
}

func nuevoHandlerPrueba() (http.Handler, *servicioFalso) {
	servicio := &servicioFalso{}
	log := slog.New(slog.NewTextHandler(io.Discard, nil))
	return NuevoServidor(servicio, validadorFalso{}, "*", log).Handler(), servicio
}

func pedir(h http.Handler, metodo, ruta, token string) *httptest.ResponseRecorder {
	req := httptest.NewRequest(metodo, ruta, nil)
	if token != "" {
		req.Header.Set("Authorization", "Bearer "+token)
	}
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec
}

func TestRutasYPermisos(t *testing.T) {
	casos := []struct {
		nombre  string
		metodo  string
		ruta    string
		token   string
		estado  int
		llamado bool
	}{
		{"salud no pide token", "GET", "/health", "", 200, false},
		{"sin token", "GET", "/reportes/consolidado", "", 401, false},
		{"token inválido", "GET", "/reportes/consolidado", "basura", 401, false},
		{"el cajero no puede", "GET", "/reportes/consolidado", "cajero", 403, false},
		{"el supervisor puede", "GET", "/reportes/consolidado", "supervisor", 200, true},
		{"el admin puede", "GET", "/reportes/consolidado", "admin", 200, true},
		{"fecha inválida", "GET", "/reportes/consolidado?fecha=ayer", "admin", 400, false},
		{"preflight CORS", "OPTIONS", "/reportes/consolidado", "", 204, false},
	}
	for _, c := range casos {
		t.Run(c.nombre, func(t *testing.T) {
			handler, servicio := nuevoHandlerPrueba()
			rec := pedir(handler, c.metodo, c.ruta, c.token)
			if rec.Code != c.estado {
				t.Fatalf("estado = %d, se esperaba %d (cuerpo: %s)", rec.Code, c.estado, rec.Body.String())
			}
			if (servicio.llamadas > 0) != c.llamado {
				t.Fatalf("servicio llamado = %v, se esperaba %v", servicio.llamadas > 0, c.llamado)
			}
		})
	}
}

func TestConsolidadoDevuelveLaFechaPedida(t *testing.T) {
	handler, _ := nuevoHandlerPrueba()
	rec := pedir(handler, "GET", "/reportes/consolidado?fecha=2026-12-01", "admin")

	var cuerpo reportes.Consolidado
	if err := json.Unmarshal(rec.Body.Bytes(), &cuerpo); err != nil {
		t.Fatal(err)
	}
	if cuerpo.Fecha != "2026-12-01" {
		t.Fatalf("fecha = %q", cuerpo.Fecha)
	}
	if rec.Header().Get("Access-Control-Allow-Origin") != "*" {
		t.Fatal("falta la cabecera CORS")
	}
}
