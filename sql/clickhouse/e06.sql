-- E6: último valor de cada série (a mesma janela de 1 h nos dois bancos)
-- nome: argmax
SELECT device_id, argMax(temperatura, time) AS temperatura, max(time) AS ultimo
FROM telemetria
WHERE time > now64(9) - INTERVAL 1 HOUR
GROUP BY device_id
-- nome: mv_estado_atual
SELECT device_id, temperatura, time AS ultimo
FROM estado_atual FINAL
