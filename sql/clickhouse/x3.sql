-- X3: as perguntas de E6 a E8, agora sobre pedidos (eventos de negócio)
-- nome: ultimo_pedido_por_produto
SELECT produto, argMax(preco, time) AS preco, max(time) AS ultimo
FROM pedidos
WHERE time > now64(9) - INTERVAL 1 DAY
GROUP BY produto
-- nome: receita_ultima_hora_por_departamento
SELECT departamento, round(sum(quantidade * preco), 2) AS receita
FROM pedidos
WHERE time > now64(9) - INTERVAL 1 HOUR
GROUP BY departamento
ORDER BY receita DESC
-- nome: receita_diaria_30d
SELECT toDate(time) AS dia, departamento, round(sum(quantidade * preco), 2) AS receita
FROM pedidos
WHERE time > now64(9) - INTERVAL 30 DAY
GROUP BY dia, departamento
ORDER BY dia, departamento
