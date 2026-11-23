# Estudos de caso

Escolha **um** caso e escreva meia página defendendo a sua escolha: ClickHouse, InfluxDB 3 (Core ou Enterprise) ou a combinação dos dois. **Cite os seus números** da matriz de decisão. Cada caso tem uma "pegadinha" que puxa para um lado sem decidir sozinha.

## 1. Frota de caminhões
50 mil veículos mandam GPS e telemetria a cada 5 s por uma rede celular instável: escritas pequenas, atrasadas e fora de ordem. A central quer o mapa "onde está cada caminhão agora" e alertas em segundos; a auditoria quer 2 anos de histórico.

## 2. Observabilidade de microsserviços
2 mil pods mandam métricas com labels de alta cardinalidade (`pod`, `endpoint`, `status`). Retenção de 15 dias. Os SREs usam Grafana e fazem consultas ad hoc durante incidentes, justamente quando a carga dá picos. A equipe é pequena.

## 3. Analytics de e-commerce em tempo real
Pedidos, carrinhos e cliques, cruzados com o catálogo e os clientes. O time de BI escreve SQL com JOINs; os painéis de receita por região são atualizados a cada minuto; o histórico é de 3 anos.

## 4. IoT industrial
2 mil sensores a 1 Hz numa planta, coletados via Telegraf (OPC-UA e Modbus). A equipe de automação não tem DBA, e o schema muda sempre que um equipamento é trocado. Só 7 dias precisam ficar online, mas os cientistas de dados querem o histórico num data lake para treinar modelos.

## 5. SaaS com dashboards para clientes
Uma plataforma multi-tenant em que milhares de usuários consultam métricas de uso dos últimos 12 meses, com filtros arbitrários e muita concorrência. Cada cliente só pode ver os próprios dados.

---

<details>
<summary>Para o professor: as pegadinhas</summary>

1. **Frota:** estado atual (Last Value Cache) × histórico longo (limites do Core). Resposta defensável: híbrido, com InfluxDB para o quente e ClickHouse (ou Parquet num lake) para o histórico.
2. **Observabilidade:** cardinalidade e consultas ad hoc em pico; equipe pequena pesa a favor de "zero DDL", mas a cardinalidade e a concorrência puxam para o outro lado.
3. **E-commerce:** parece "tempo real", mas a forma é analítica (JOINs, histórico de anos): ClickHouse.
4. **IoT industrial:** zero DDL, schema que muda e formato aberto puxam para o InfluxDB 3 (com o Parquet indo para o lake).
5. **SaaS:** concorrência analítica, histórico longo e isolamento por tenant: ClickHouse, com o tenant no `ORDER BY`.

</details>
