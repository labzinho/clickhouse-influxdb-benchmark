-- E5: média por série na última hora ({table} = card_<n> ou card_<n>_lc)
SELECT device_id, avg(temperatura) AS t
FROM {table}
WHERE time > now64(9) - INTERVAL 1 HOUR
GROUP BY device_id
