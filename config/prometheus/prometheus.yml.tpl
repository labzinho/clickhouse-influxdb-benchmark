# Gerado no boot do hub (os IPs privados entram no lugar das variáveis).
global:
  scrape_interval: 5s
scrape_configs:
  - job_name: node
    static_configs:
      - targets: ["${CLICKHOUSE_NODE_TARGET}"]
        labels: { maquina: clickhouse }
      - targets: ["${INFLUXDB_NODE_TARGET}"]
        labels: { maquina: influxdb }
