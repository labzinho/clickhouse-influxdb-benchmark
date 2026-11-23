-- E7: os quatro painéis do dashboard "Sala de controle"
-- nome: media_por_site_10s
SELECT toStartOfInterval(time, INTERVAL 10 SECOND) AS t, site, avg(temperatura) AS temperatura
FROM telemetria
WHERE time > now64(9) - INTERVAL 15 MINUTE
GROUP BY t, site
ORDER BY t, site
-- nome: vibracao_max_por_modelo
SELECT modelo, max(vibracao) AS vibracao
FROM telemetria
WHERE time > now64(9) - INTERVAL 1 HOUR
GROUP BY modelo
ORDER BY modelo
-- nome: pontos_por_minuto
SELECT toStartOfMinute(time) AS t, count() AS pontos
FROM telemetria
WHERE time > now64(9) - INTERVAL 1 HOUR
GROUP BY t
ORDER BY t
-- nome: top10_mais_quentes
SELECT device_id, avg(temperatura) AS temperatura
FROM telemetria
WHERE time > now64(9) - INTERVAL 15 MINUTE
GROUP BY device_id
ORDER BY temperatura DESC
LIMIT 10
