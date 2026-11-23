-- E8: média diária por site nos 30 dias
SELECT date_bin(INTERVAL '1 day', time) AS dia, site, avg(temperatura) AS temp_media, count(*) AS pontos
FROM telemetria
WHERE time >= now() - INTERVAL '30 days'
GROUP BY 1, 2
ORDER BY 1, 2
