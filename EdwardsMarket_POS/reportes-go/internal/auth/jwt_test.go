package auth

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"testing"
	"time"
)

const secretoPrueba = "clave-de-prueba"

func codificar(t *testing.T, valor any) string {
	t.Helper()
	crudo, err := json.Marshal(valor)
	if err != nil {
		t.Fatal(err)
	}
	return base64.RawURLEncoding.EncodeToString(crudo)
}

func firmar(t *testing.T, secreto string, cabecera, claims map[string]any) string {
	t.Helper()
	cuerpo := codificar(t, cabecera) + "." + codificar(t, claims)
	mac := hmac.New(sha256.New, []byte(secreto))
	mac.Write([]byte(cuerpo))
	return cuerpo + "." + base64.RawURLEncoding.EncodeToString(mac.Sum(nil))
}

func TestValidar(t *testing.T) {
	ahora := time.Unix(1_800_000_000, 0)
	validador := NuevoValidador(secretoPrueba)
	validador.ahora = func() time.Time { return ahora }

	cabecera := map[string]any{"alg": "HS256", "typ": "JWT"}
	vigente := ahora.Add(time.Hour).Unix()

	casos := []struct {
		nombre  string
		token   string
		esperar error
		rol     string
	}{
		{"token válido", firmar(t, secretoPrueba, cabecera, map[string]any{"token_type": "access", "exp": vigente, "rol": "ADMIN"}), nil, "ADMIN"},
		{"expirado", firmar(t, secretoPrueba, cabecera, map[string]any{"token_type": "access", "exp": ahora.Add(-time.Minute).Unix(), "rol": "ADMIN"}), ErrTokenExpirado, ""},
		{"firma de otra clave", firmar(t, "otra-clave", cabecera, map[string]any{"token_type": "access", "exp": vigente, "rol": "ADMIN"}), ErrTokenInvalido, ""},
		{"algoritmo none", firmar(t, secretoPrueba, map[string]any{"alg": "none"}, map[string]any{"token_type": "access", "exp": vigente}), ErrTokenInvalido, ""},
		{"es un refresh token", firmar(t, secretoPrueba, cabecera, map[string]any{"token_type": "refresh", "exp": vigente}), ErrTokenInvalido, ""},
		{"sin expiración", firmar(t, secretoPrueba, cabecera, map[string]any{"token_type": "access"}), ErrTokenExpirado, ""},
		{"formato roto", "esto.no.es.un.jwt", ErrTokenInvalido, ""},
		{"vacío", "", ErrTokenInvalido, ""},
	}

	for _, c := range casos {
		t.Run(c.nombre, func(t *testing.T) {
			claims, err := validador.Validar(c.token)
			if !errors.Is(err, c.esperar) {
				t.Fatalf("error = %v, se esperaba %v", err, c.esperar)
			}
			if c.esperar == nil && claims.Rol != c.rol {
				t.Fatalf("rol = %q, se esperaba %q", claims.Rol, c.rol)
			}
		})
	}
}
