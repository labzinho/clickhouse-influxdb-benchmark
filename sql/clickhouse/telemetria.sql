-- ajustado: ORDER BY por série + Delta no tempo + ZSTD (medido no protótipo: o melhor para estes dados)
CREATE TABLE IF NOT EXISTS telemetria (
  time        DateTime64(9)          CODEC(Delta, ZSTD),
  site        LowCardinality(String),
  modelo      LowCardinality(String),
  device_id   String,
  temperatura Float64                CODEC(ZSTD),
  umidade     Float64                CODEC(ZSTD),
  vibracao    Float64                CODEC(ZSTD),
  bateria     Float64                CODEC(ZSTD)
) ENGINE = MergeTree
PARTITION BY toDate(time)
ORDER BY (site, device_id, time)
