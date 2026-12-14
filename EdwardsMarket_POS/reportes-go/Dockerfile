# --- Compilación ---
FROM golang:1.23-bookworm AS compilar
WORKDIR /src
COPY . .
# go mod tidy genera go.sum (la primera vez) y descarga pgx
RUN go mod tidy && CGO_ENABLED=0 go build -trimpath -o /out/reportes ./cmd/reportes

# --- Imagen final, pequeña ---
FROM alpine:3.20
RUN adduser -D -u 10001 app
USER app
COPY --from=compilar /out/reportes /usr/local/bin/reportes
EXPOSE 8081
ENTRYPOINT ["reportes"]
