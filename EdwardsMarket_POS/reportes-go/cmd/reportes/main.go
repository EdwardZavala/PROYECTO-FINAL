// Servicio de reportes de EdwardsMarket POS.
// Lee PostgreSQL (solo lectura), valida los JWT de Django y arma el reporte
// consolidado con goroutines.
package main

import (
	"context"
	"database/sql"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"edwardsmarket/reportes/internal/auth"
	"edwardsmarket/reportes/internal/config"
	"edwardsmarket/reportes/internal/httpapi"
	"edwardsmarket/reportes/internal/reportes"
	"edwardsmarket/reportes/internal/repositorio"
)

func main() {
	log := slog.New(slog.NewJSONHandler(os.Stdout, nil))

	cfg, err := config.Cargar()
	if err != nil {
		log.Error("configuración inválida", "error", err)
		os.Exit(1)
	}

	// Se cierra con Ctrl+C o con la señal SIGTERM de Docker.
	ctx, detener := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer detener()

	db, err := conectar(ctx, cfg.DatabaseURL, log)
	if err != nil {
		log.Error("no se pudo conectar a la base de datos", "error", err)
		os.Exit(1)
	}
	defer db.Close()

	servicio := reportes.NuevoServicio(repositorio.NuevoPostgres(db), cfg.TTLCache)
	api := httpapi.NuevoServidor(servicio, auth.NuevoValidador(cfg.Secreto), cfg.OrigenCORS, log)

	servidor := &http.Server{
		Addr:              ":" + cfg.Puerto,
		Handler:           api.Handler(),
		ReadHeaderTimeout: 5 * time.Second,
		WriteTimeout:      15 * time.Second,
		IdleTimeout:       60 * time.Second,
	}

	go func() {
		log.Info("servicio de reportes escuchando", "puerto", cfg.Puerto)
		if err := servidor.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Error("el servidor se detuvo", "error", err)
			detener()
		}
	}()

	<-ctx.Done()
	log.Info("apagando…")
	apagado, cancelar := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancelar()
	if err := servidor.Shutdown(apagado); err != nil {
		log.Error("apagado forzado", "error", err)
	}
}

// conectar abre el pool y reintenta mientras PostgreSQL termina de arrancar.
func conectar(ctx context.Context, url string, log *slog.Logger) (*sql.DB, error) {
	db, err := sql.Open("pgx", url)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(10)
	db.SetMaxIdleConns(5)
	db.SetConnMaxLifetime(30 * time.Minute)

	var ultimo error
	for intento := 1; intento <= 10; intento++ {
		ping, cancelar := context.WithTimeout(ctx, 3*time.Second)
		ultimo = db.PingContext(ping)
		cancelar()
		if ultimo == nil {
			return db, nil
		}
		log.Warn("esperando la base de datos", "intento", intento, "error", ultimo)
		select {
		case <-time.After(2 * time.Second):
		case <-ctx.Done():
			db.Close()
			return nil, ctx.Err()
		}
	}
	db.Close()
	return nil, ultimo
}
