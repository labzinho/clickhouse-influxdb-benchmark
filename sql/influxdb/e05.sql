-- E5: média por série na última hora ({table} = card_<n>)
SELECT device_id, avg(temperatura) AS t
FROM {table}
WHERE time > now() - INTERVAL '1 hour'
GROUP BY device_id
