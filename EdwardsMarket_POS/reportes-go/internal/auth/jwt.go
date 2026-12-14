// Package auth valida los JWT que emite Django (SimpleJWT, algoritmo HS256).
package auth

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"strings"
	"time"
)

var (
	ErrTokenInvalido = errors.New("token inválido")
	ErrTokenExpirado = errors.New("token expirado")
)

type Claims struct {
	TipoToken string `json:"token_type"`
	Exp       int64  `json:"exp"`
	Rol       string `json:"rol"`
	Usuario   string `json:"username"`
}

type Validador struct {
	secreto []byte
	ahora   func() time.Time
}

func NuevoValidador(secreto string) *Validador {
	return &Validador{secreto: []byte(secreto), ahora: time.Now}
}

// Validar comprueba firma, algoritmo, tipo de token y expiración.
func (v *Validador) Validar(token string) (Claims, error) {
	partes := strings.Split(token, ".")
	if len(partes) != 3 {
		return Claims{}, ErrTokenInvalido
	}

	var cabecera struct {
		Alg string `json:"alg"`
	}
	if err := decodificar(partes[0], &cabecera); err != nil || cabecera.Alg != "HS256" {
		return Claims{}, ErrTokenInvalido // rechaza también alg "none"
	}

	firma, err := base64.RawURLEncoding.DecodeString(strings.TrimRight(partes[2], "="))
	if err != nil {
		return Claims{}, ErrTokenInvalido
	}
	mac := hmac.New(sha256.New, v.secreto)
	mac.Write([]byte(partes[0] + "." + partes[1]))
	if !hmac.Equal(firma, mac.Sum(nil)) {
		return Claims{}, ErrTokenInvalido
	}

	var claims Claims
	if err := decodificar(partes[1], &claims); err != nil {
		return Claims{}, ErrTokenInvalido
	}
	if claims.TipoToken != "access" {
		return Claims{}, ErrTokenInvalido
	}
	if claims.Exp == 0 || v.ahora().Unix() >= claims.Exp {
		return Claims{}, ErrTokenExpirado
	}
	return claims, nil
}

func decodificar(segmento string, destino any) error {
	crudo, err := base64.RawURLEncoding.DecodeString(strings.TrimRight(segmento, "="))
	if err != nil {
		return err
	}
	return json.Unmarshal(crudo, destino)
}
