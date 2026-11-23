-- ingênuo: "do jeito óbvio"
CREATE TABLE IF NOT EXISTS telemetria_ingenua (
  time DateTime64(9), site String, modelo String, device_id String,
  temperatura Float64, umidade Float64, vibracao Float64, bateria Float64
) ENGINE = MergeTree ORDER BY time
