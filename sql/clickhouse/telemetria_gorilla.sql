-- "receita": Gorilla em todos os floats, como sugerem muitos guias de séries temporais
CREATE TABLE IF NOT EXISTS telemetria_gorilla (
  time        DateTime64(9)          CODEC(Delta, ZSTD),
  site        LowCardinality(String),
  modelo      LowCardinality(String),
  device_id   String,
  temperatura Float64                CODEC(Gorilla, ZSTD),
  umidade     Float64                CODEC(Gorilla, ZSTD),
  vibracao    Float64                CODEC(Gorilla, ZSTD),
  bateria     Float64                CODEC(Gorilla, ZSTD)
) ENGINE = MergeTree
PARTITION BY toDate(time)
ORDER BY (site, device_id, time)
