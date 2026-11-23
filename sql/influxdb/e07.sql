-- E7: os quatro painéis do dashboard "Sala de controle"
-- nome: media_por_site_10s
SELECT date_bin(INTERVAL '10 seconds', time) AS time, site, avg(temperatura) AS temperatura
FROM telemetria
WHERE time > now() - INTERVAL '15 minutes'
GROUP BY 1, 2
ORDER BY 1, 2
-- nome: vibracao_max_por_modelo
SELECT modelo, max(vibracao) AS vibracao
FROM telemetria
WHERE time > now() - INTERVAL '1 hour'
GROUP BY modelo
ORDER BY modelo
-- nome: pontos_por_minuto
SELECT date_bin(INTERVAL '1 minute', time) AS time, count(*) AS pontos
FROM telemetria
WHERE time > now() - INTERVAL '1 hour'
GROUP BY 1
ORDER BY 1
-- nome: top10_mais_quentes
SELECT device_id, avg(temperatura) AS temperatura
FROM telemetria
WHERE time > now() - INTERVAL '15 minutes'
GROUP BY device_id
ORDER BY temperatura DESC
LIMIT 10
