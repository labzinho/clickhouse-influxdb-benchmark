-- E9: SQL analítico com JOIN (pedidos × clientes)
-- nome: receita_uf_semana
SELECT c.uf, toStartOfInterval(p.time, INTERVAL 7 DAY) AS semana, round(sum(p.quantidade * p.preco), 2) AS receita
FROM pedidos AS p
JOIN clientes AS c ON p.cliente_id = c.id
GROUP BY c.uf, semana
ORDER BY c.uf, semana
-- nome: receita_uf_semana_dictget
SELECT dictGet('dic_clientes', 'uf', p.cliente_id) AS uf, toStartOfInterval(p.time, INTERVAL 7 DAY) AS semana,
       round(sum(p.quantidade * p.preco), 2) AS receita
FROM pedidos AS p
GROUP BY uf, semana
ORDER BY uf, semana
-- nome: top10_clientes
SELECT c.nome, c.uf, round(sum(p.quantidade * p.preco), 2) AS total
FROM pedidos AS p
JOIN clientes AS c ON p.cliente_id = c.id
GROUP BY c.nome, c.uf
ORDER BY total DESC
LIMIT 10
-- nome: p95_ticket
SELECT round(quantile(0.95)(quantidade * preco), 2) AS p95_ticket
FROM pedidos
