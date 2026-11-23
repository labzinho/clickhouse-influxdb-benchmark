-- E9: SQL analítico com JOIN (pedidos × clientes); clientes foi gravada como série temporal
-- nome: receita_uf_semana
SELECT c.uf, date_bin(INTERVAL '7 days', p.time) AS semana, round(sum(p.quantidade * p.preco), 2) AS receita
FROM pedidos AS p
JOIN clientes AS c ON p.cliente_id = c.cliente_id
GROUP BY 1, 2
ORDER BY 1, 2
-- nome: top10_clientes
SELECT c.nome, c.uf, round(sum(p.quantidade * p.preco), 2) AS total
FROM pedidos AS p
JOIN clientes AS c ON p.cliente_id = c.cliente_id
GROUP BY 1, 2
ORDER BY total DESC
LIMIT 10
-- nome: p95_ticket
SELECT round(approx_percentile_cont(p.quantidade * p.preco, 0.95), 2) AS p95_ticket
FROM pedidos AS p
