// Package config lee la configuración del servicio desde variables de entorno.
package config

import (
	"errors"
	"net"
	"net/url"
	"os"
	"strconv"
	"time"
)

type Config struct {
	Puerto      string
	DatabaseURL string
	Secreto     string // el mismo SECRET_KEY de Django: firma los JWT
	OrigenCORS  string
	TTLCache    time.Duration
}

func Cargar() (Config, error) {
	secreto := primero(os.Getenv("JWT_SECRET"), os.Getenv("DJANGO_SECRET_KEY"))
	if secreto == "" {
		return Config{}, errors.New("falta JWT_SECRET o DJANGO_SECRET_KEY")
	}

	ttl := 15
	if v, err := strconv.Atoi(os.Getenv("CACHE_TTL_SEGUNDOS")); err == nil && v >= 0 {
		ttl = v
	}

	return Config{
		Puerto:      primero(os.Getenv("REPORTES_PORT"), "8081"),
		DatabaseURL: urlBaseDatos(),
		Secreto:     secreto,
		OrigenCORS:  primero(os.Getenv("CORS_ORIGIN"), "*"),
		TTLCache:    time.Duration(ttl) * time.Second,
	}, nil
}

func urlBaseDatos() string {
	if u := os.Getenv("DATABASE_URL"); u != "" {
		return u
	}
	u := url.URL{
		Scheme:   "postgres",
		User:     url.UserPassword(os.Getenv("POSTGRES_USER"), os.Getenv("POSTGRES_PASSWORD")),
		Host:     net.JoinHostPort(primero(os.Getenv("POSTGRES_HOST"), "db"), primero(os.Getenv("POSTGRES_PORT"), "5432")),
		Path:     "/" + os.Getenv("POSTGRES_DB"),
		RawQuery: "sslmode=disable",
	}
	return u.String()
}

func primero(valores ...string) string {
	for _, v := range valores {
		if v != "" {
			return v
		}
	}
	return ""
}
