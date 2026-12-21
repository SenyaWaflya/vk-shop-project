# MinIO RELEASE.2025-10-15T17-29-55Z, built from the upstream commit.
FROM golang:1.25-alpine AS builder
ENV CGO_ENABLED=0 GOMEMLIMIT=1800MiB GOMAXPROCS=3
RUN --mount=type=cache,target=/go/pkg/mod \
    --mount=type=cache,target=/root/.cache/go-build \
    go install -trimpath -ldflags="-s -w \
      -X github.com/minio/minio/cmd.Version=2025-10-15T17:29:55Z \
      -X github.com/minio/minio/cmd.ReleaseTag=RELEASE.2025-10-15T17-29-55Z \
      -X github.com/minio/minio/cmd.CommitID=9e49d5e7a648f00e26f2246f4dc28e6b07f8c84a \
      -X github.com/minio/minio/cmd.ShortCommitID=9e49d5e7a648" \
      github.com/minio/minio@v0.0.0-20251015172955-9e49d5e7a648

FROM alpine:3.23
RUN addgroup -S -g 10001 minio && adduser -S -u 10001 -G minio minio \
    && mkdir /data && chown minio:minio /data
COPY --from=builder /go/bin/minio /usr/local/bin/minio
USER minio
ENTRYPOINT ["/usr/local/bin/minio"]
CMD ["server", "/data"]
