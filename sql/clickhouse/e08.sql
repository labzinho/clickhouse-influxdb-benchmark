-- E8: média diária por site nos 30 dias ({table} = telemetria_ingenua | telemetria)
SELECT toDate(time) AS dia, site, avg(temperatura) AS temp_media, count() AS pontos
FROM {table}
WHERE time >= now64(9) - INTERVAL 30 DAY
GROUP BY dia, site
ORDER BY dia, site
