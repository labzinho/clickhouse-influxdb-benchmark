# Caderno de previsões

Preencha **antes** de rodar cada experimento (coluna "meu palpite") e **depois** (colunas "medido" e "por quê"). Errar o palpite faz parte do método.

## A pergunta (seção 0)

> *"Se o ClickHouse opera em baixa latência e o InfluxDB armazena os dados em Parquet, não há motivo para usar o InfluxDB para séries temporais: o ClickHouse é mais generalista e também aguenta alta demanda de ingestão e de consulta em tempo real."*

**Minha resposta hoje (três linhas):**

-
-
-

## Palpites e medições

| # | Pergunta | Meu palpite (quem vence? por quanto?) | Medido | Por quê (qual peça da arquitetura?) |
|---|---|---|---|---|
| E0 | Quantos pontos/s o hub envia para um endpoint nulo? | | | |
| E1 | Carga de 10,8 mi de linhas: tempo e bytes por ponto. Ordem das três tabelas do ClickHouse por tamanho? | | | |
| E2 | 200 sensores, um ponto por requisição: confirmação e CPU em cada variação | | | |
| E3 | Depois de confirmada, em quanto tempo a escrita aparece numa consulta? | | | |
| E4 | Chegou uma tag e um field novos, e um valor de tipo errado | | | |
| E5 | De 1 mil para 100 mil séries: o que cresce em cada um? | | | |
| E6 | Último valor de cada um dos 500 sensores | | | |
| E7 | Dashboard recente com 10 e 50 usuários, com dados chegando | | | |
| E8 | Média diária por site em 30 dias | | | |
| E9 | JOIN de pedidos com clientes | | | |
| E10 | Apagar um sensor; manter só 90 dias | | | |

## Matriz de decisão (fechamento)

Para cada critério, anote o experimento que deu a evidência, o seu número e para que lado ele aponta.

| Critério | Experimento | Meu número | Aponta para |
|---|---|---|---|
| Quem modela (DDL × schema na escrita) | | | |
| Padrão de escrita (lotes × muitos emissores pequenos) | | | |
| Frescor (escrevi, quando leio?) | | | |
| Estado atual (último valor) | | | |
| Dashboard recente com concorrência | | | |
| Histórico longo | | | |
| SQL analítico / JOIN | | | |
| Cardinalidade | | | |
| Ciclo de vida (retenção, deleção) | | | |
| Formato aberto (Parquet, object store) | | | |
| Edição e licença | | | |

## A pergunta, de novo

**O que mudou na minha resposta, e por quê:**

-
