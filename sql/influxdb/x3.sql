-- X3: as perguntas de E6 a E8, agora sobre pedidos (eventos de negócio)
-- nome: ultimo_pedido_por_produto
SELECT produto, preco, time AS ultimo FROM (
  SELECT produto, preco, time, row_number() OVER (PARTITION BY produto ORDER BY time DESC) AS rn
  FROM pedidos
  WHERE time > now() - INTERVAL '1 day'
) WHERE rn = 1
-- nome: receita_ultima_hora_por_departamento
SELECT departamento, round(sum(quantidade * preco), 2) AS receita
FROM pedidos
WHERE time > now() - INTERVAL '1 hour'
GROUP BY departamento
ORDER BY receita DESC
-- nome: receita_diaria_30d
SELECT date_bin(INTERVAL '1 day', time) AS dia, departamento, round(sum(quantidade * preco), 2) AS receita
FROM pedidos
WHERE time > now() - INTERVAL '30 days'
GROUP BY 1, 2
ORDER BY 1, 2
