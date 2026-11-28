#!/usr/bin/env bash
# Sobe um banco (configuração padrão) + node_exporter na máquina atual.
#   ambiente/infra/db-up.sh clickhouse | influxdb
# O InfluxDB lê flags extras do `influxdb3 serve` de $CONTROLE/influxdb.args a cada partida:
# é assim que o `bench restart influxdb --query-file-limit 5000` funciona.
# Variáveis: CH_IMAGE, IX_IMAGE, NE_IMAGE, CONTROLE (padrão /var/lib/bench/controle), RESET=1 apaga os dados.
set -euo pipefail
CH_IMAGE=${CH_IMAGE:-clickhouse/clickhouse-server:26.10.4.207}
IX_IMAGE=${IX_IMAGE:-influxdb:3.12.3-core}
NE_IMAGE=${NE_IMAGE:-prom/node-exporter:v1.10.2}
CONTROLE=${CONTROLE:-/var/lib/bench/controle}
what=${1:?uso: $0 clickhouse|influxdb}

if ! docker ps --format '{{.Names}}' | grep -qx node-exporter; then
  docker rm -f node-exporter >/dev/null 2>&1 || true
  docker run -d --name node-exporter --restart unless-stopped --net host --pid host \
    -v /:/host:ro,rslave "$NE_IMAGE" --path.rootfs=/host >/dev/null
fi

case $what in
  clickhouse)
    docker rm -f clickhouse >/dev/null 2>&1 || true
    [[ "${RESET:-0}" == 1 ]] && docker volume rm -f ch-data >/dev/null
    docker run -d --name clickhouse --restart unless-stopped \
      --ulimit nofile=262144:262144 -p 8123:8123 -p "${CH_NATIVE_PORT:-9000}:9000" \
      -e CLICKHOUSE_PASSWORD=bench -v ch-data:/var/lib/clickhouse "$CH_IMAGE" >/dev/null
    until curl -sf localhost:8123/ping >/dev/null; do sleep 1; done
    ;;
  influxdb)
    mkdir -p "$CONTROLE" && touch "$CONTROLE/influxdb.args"
    docker rm -f influxdb >/dev/null 2>&1 || true
    [[ "${RESET:-0}" == 1 ]] && docker volume rm -f ix-data >/dev/null
    docker run -d --name influxdb --restart unless-stopped -p 8181:8181 \
      -v ix-data:/var/lib/influxdb3 -v "$CONTROLE":/controle:ro --entrypoint /bin/sh "$IX_IMAGE" -c \
      'exec influxdb3 serve --node-id node0 --object-store file --data-dir /var/lib/influxdb3/data --without-auth $(cat /controle/influxdb.args)' >/dev/null
    until curl -s -o /dev/null localhost:8181/health; do sleep 1; done
    ;;
  *) echo "uso: $0 clickhouse|influxdb" >&2; exit 1 ;;
esac
docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}'
