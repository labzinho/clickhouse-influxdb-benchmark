-- E6: último valor de cada série (a mesma janela de 1 h nos dois bancos)
-- nome: sem_cache
SELECT device_id, temperatura, time AS ultimo FROM (
  SELECT device_id, temperatura, time,
         row_number() OVER (PARTITION BY device_id ORDER BY time DESC) AS rn
  FROM telemetria
  WHERE time > now() - INTERVAL '1 hour'
) WHERE rn = 1
-- nome: last_value_cache
SELECT device_id, temperatura, time AS ultimo
FROM last_cache('telemetria', 'lvc_e6')
