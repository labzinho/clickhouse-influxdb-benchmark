# Proposta: `clickhouse-influxdb-benchmark`

Documento de trabalho para revisão do Prof. Barbosa. Nada aqui foi implementado ainda: este arquivo descreve **o que** o repositório terá, **por quê** e **como** a aula se desenrola. Depois de aprovado, ele vira o roteiro para escrever o `README.md`, o harness e o `launch-lab.sh`.

Diagrama-amostra (para validar o estilo): [`diagramas/01b-caminho-da-escrita.svg`](diagramas/01b-caminho-da-escrita.svg), com a cena editável em `diagramas/01b-caminho-da-escrita.excalidraw`.

---

## 0. A pergunta que o repositório responde

> "Se o ClickHouse opera em baixa latência e o InfluxDB armazena os dados em Parquet, não há motivo para usar o InfluxDB para séries temporais: o ClickHouse é mais generalista e também aguenta alta demanda de ingestão e consumo em tempo real."

A pergunta mistura uma conclusão defensável com uma premissa falsa, e o laboratório foi desenhado para o aluno separar as duas com as próprias medições.

**A premissa falsa:** "Parquet, logo lento". No InfluxDB 3, o dado recente **não é lido do Parquet**. A escrita vai para o WAL (gravado a cada 1 s), passa a ser consultável num buffer em memória no formato Apache Arrow e só vira Parquet depois, no snapshot (após ~10 min de escrita contínua ou, no máximo, 1 h), em arquivos que cobrem janelas de 10 min (`gen1-duration`). O Parquet é a camada fria e barata, não o caminho da consulta quente. E a premissa cai também ao contrário: no protótipo, para um histórico de 30 dias, o Parquet foi **~115× mais rápido** que o buffer em memória. O ClickHouse, por sua vez, também é colunar, comprimido e imutável em disco (parts + merges). Os dois têm a mesma família de ideias e otimizam pontos diferentes.

**A conclusão defensável:** sim, o ClickHouse substitui o InfluxDB em muitos cenários, e há muitas plataformas de observabilidade construídas sobre ele. A pergunta certa não é "qual é mais rápido", mas **qual trade-off o seu caso de uso quer pagar**. O laboratório faz o aluno chegar a cinco eixos de diferença:

| Eixo | InfluxDB 3 (Core) tende a ganhar quando… | ClickHouse tende a ganhar quando… |
|---|---|---|
| **Quem modela** | as fontes são heterogêneas e mudam sem aviso; ninguém quer escrever DDL (schema-on-write implícito) | há um time que modela: `ORDER BY`, partições, tipos e codecs bem escolhidos multiplicam o desempenho |
| **Padrão de escrita** | muitos emissores mandam poucos pontos com frequência (sensores, agentes) | a escrita chega em lotes, ou passa por uma camada que agrupa (Kafka, `async_insert`) |
| **Padrão de leitura** | "estado atual", janelas recentes, dashboards de monitoração | analítico amplo: histórico longo, JOINs, window functions, alta concorrência analítica |
| **Arquitetura de armazenamento** | o dado precisa ficar em formato aberto (Parquet) num object store, legível por outras engines | desempenho máximo em disco local, com formato próprio (MergeTree) |
| **Edição/licença** | o Core basta: dados recentes num único nó | é preciso histórico longo e completo em open source (o Core não compacta e limita arquivos por consulta) |

O aluno não recebe essa tabela pronta: ele a reconstrói na **matriz de decisão** do final, preenchida com as evidências dos experimentos.

---

## 1. Decisões tomadas na entrevista

| Tema | Decisão |
|---|---|
| Público | Pós/MBA em dados |
| Pré-requisito | Recomendados: `clickhouse-columnstore-demo` e `influxdb-timeseries-demo`. O lab traz uma revisão curta de cada produto |
| Duração | Uma aula de 3 a 4 h |
| Formato | Individual e guiado, com estudo de caso final |
| Infraestrutura | **3 instâncias EC2 `m5.xlarge`** (4 vCPU, 16 GB, sem burst): uma para o ClickHouse, uma para o InfluxDB e um **hub** (gerador de carga + posto de trabalho do aluno) |
| Hub | Único ponto de acesso do aluno: code-server, harness, CLIs dos dois bancos, DuckDB e Grafana |
| Imagem | A imagem do hub fica em repositório separado e é publicada em `ghcr.io/infobarbosa/...`, no padrão atual. As máquinas dos bancos usam imagens oficiais |
| Execução local | Apêndice obrigatório (`compose.yaml`, amd64 e arm64), com o aviso de que os números não são comparáveis aos da EC2 |
| Produtos | **ClickHouse** (single node) × **InfluxDB 3 Core**. Sem terceiro produto |
| Domínio dos dados | **Os dois**: telemetria IoT (carga principal) e `pedidos` (contraponto, com continuidade dos labs anteriores) |
| Carga e medição | Harness próprio em **Python**, legível pelo aluno |
| Volume | ~10 a 20 milhões de pontos de histórico |
| Cardinalidade | Experimento explícito, em degraus |
| Schema do ClickHouse | **Ingênuo → ajustado** |
| Divisão do material | Trilha principal em aula + "Para ir além" com o mesmo harness |
| Formato aberto / lake | Experimento extra |
| Imagens | Excalidraw + SVG em `diagramas/`, padrão do `mysql-rowstore-demo`, com alt text descritivo |
| Didática | **Prever → medir → explicar**, fechando com matriz de decisão e estudo de caso |
| Resultados | CSV em `results/` + Grafana no hub, com os dois bancos lado a lado |
| Consolidação da turma | Não |
| Telegraf | Só citado na parte conceitual |
| Metodologia de benchmark | Seção curta antes da prática |
| Estudos de caso | Eu proponho cinco (seção 6) |

---

## 2. Objetivos de aprendizagem

Ao final, o aluno deve ser capaz de:

1. Explicar o **caminho da escrita** e o **caminho da leitura** de cada banco e prever, a partir deles, como cada um reage a um padrão de carga.
2. Desmontar a premissa "Parquet = lento" com uma medição de frescor (write→read).
3. Mostrar por que o ClickHouse **exige modelagem** (ingênuo × ajustado) e o InfluxDB não, e o que se ganha e se perde com isso.
4. Identificar os limites do **InfluxDB 3 Core** (sem compactação, `--query-file-limit`, retenção aplicada na consulta, sem DELETE de linhas) e separar o que é limite do produto do que é limite da edição.
5. Conduzir um benchmark minimamente honesto: aquecimento, repetições, percentis, gerador que não é o gargalo, mesmas condições.
6. Escolher e **defender** um produto para um cenário real com uma matriz de decisão baseada em evidências.

---

## 3. Estrutura do repositório

```
clickhouse-influxdb-benchmark/
├── README.md                  # o tutorial (Parte I conceitual + Parte II prática)
├── launch-lab.sh              # provisiona as 3 EC2 pelo CloudShell
├── compose.yaml               # execução local (apêndice)
├── LICENSE
├── diagramas/                 # .excalidraw + .svg, mesmo nome; README.md com a tabela arquivo → seção
├── images/logos/              # clickhouse.svg, influxdb.svg
├── config/
│   ├── clickhouse/            # overrides mínimos (usuário, log de consultas)
│   ├── influxdb/              # flags do `influxdb3 serve` (padrões documentados)
│   ├── prometheus/            # prometheus.yml (scrape dos node_exporter dos dois bancos)
│   └── grafana/               # datasources + dashboards provisionados
├── sql/
│   ├── clickhouse/            # DDL ingênuo e ajustado; consultas de cada experimento
│   └── influxdb/              # as mesmas consultas, com a mesma semântica, em SQL do InfluxDB 3
├── bench/                     # harness Python (pacote instalável; a imagem do hub o instala daqui)
│   ├── gen.py                 # gera os datasets determinísticos (seed fixa) em Parquet
│   ├── load.py                # carga histórica
│   ├── produce.py             # produtor contínuo (tempo real), igual para os dois
│   ├── experiments/           # e00_calibracao.py … e10_retencao.py, x1…x5
│   └── report.py              # resumo no terminal + CSV em results/
├── caderno/
│   └── previsoes.md           # folha do aluno: palpite → resultado → explicação, e a matriz de decisão
├── casos/
│   └── estudos-de-caso.md     # os cinco cenários do desafio final
└── results/                   # (gitignored) CSVs gerados na execução
```

> As consultas ficam em arquivos `.sql` separados por banco, lado a lado, para o aluno comparar a mesma pergunta nos dois dialetos (`date_bin` × `toStartOfInterval`, `last_cache()` × `argMax`). O harness só lê esses arquivos e cronometra: não há SQL escondido no Python.

---

## 4. Parte I: conceitual (~50 min)

Cada subseção abaixo vira uma seção do README, com o diagrama indicado. A Parte I não repete os labs anteriores: ela parte deles e compara.

### 1.1. A pergunta (provocação)
Abre o README com a pergunta literal e pede ao aluno que registre, em `caderno/previsoes.md`, a resposta que daria **hoje**. Ele volta a ela no final.

### 1.2. Revisão relâmpago dos dois produtos
Meia página de cada, com links para os labs anteriores: MergeTree, parts e merges, compressão por coluna; Line Protocol, tags × fields, stack FDAP.
- Diagrama **`01a-dois-colunares`**: lado a lado, a part do ClickHouse (um `.bin` por coluna) e o arquivo Parquet do InfluxDB (row groups → column chunks). Mensagem: **os dois são colunares e imutáveis em disco**; a diferença não está aí.

### 1.3. O caminho da escrita ★ (diagrama-amostra)
- Diagrama **`01b-caminho-da-escrita`** (já desenhado; veja o SVG).
- ClickHouse: `INSERT` → buffer do `async_insert` (**ligado por padrão** na 26.10, com `wait_for_async_insert=1` e espera adaptativa de 50 a 200 ms) → uma **part nova** por flush do buffer → merges em segundo plano. Com `async_insert=0`, vira uma part por INSERT, visível assim que o INSERT retorna. Consequência: o ClickHouse quer **lotes**; o padrão atual agrupa no servidor, a troco de latência (medido no protótipo: ~120 ms × ~5 ms).
- InfluxDB 3: Line Protocol → **WAL** (flush a cada 1 s; a escrita é confirmada depois do flush, a menos que se use `no_sync=true`) → **buffer Arrow em memória, já consultável** → snapshot em **Parquet** quando o WAL junta 600 arquivos (~10 min de escrita contínua), quando o dado não persistido faz 1 h ou quando o buffer chega a 50 % da RAM; cada arquivo cobre uma janela de `gen1-duration` (10 min) → object store. No Core, **ninguém compacta** depois.
- O ponto central da aula: **os dois agrupam escritas**. O ClickHouse agrupa no `async_insert` (padrão, desligável por consulta); o InfluxDB agrupa sempre, no WAL. Por isso as latências de escrita de um e de outro surpreendem (experimento E2).

### 1.4. O caminho da leitura
- Diagrama **`01c-caminho-da-leitura`**.
- ClickHouse: índice primário **esparso** (uma marca a cada 8.192 linhas, os *granules*), poda de partições, colunas lidas sob demanda. O `ORDER BY` da tabela decide quais consultas são baratas.
- InfluxDB 3: a consulta junta o **buffer em memória** com os arquivos Parquet; os arquivos são podados por **tempo**. O buffer é rápido para o dado recente, mas não para um intervalo longo: no protótipo, 30 dias ainda em memória levaram 177 s, e os mesmos dados em Parquet, 1,5 s. O Core recusa consultas que precisariam abrir mais de `--query-file-limit` arquivos (432 por padrão, cerca de 72 h de dados com `gen1-duration` de 10 min). **Last Value Cache** e **Distinct Value Cache** respondem "valor atual" e "valores distintos" direto da memória.

### 1.5. Quem modela? Schema-on-write × DDL
- Diagrama **`01d-quem-modela`**.
- InfluxDB: tabelas e colunas nascem do Line Protocol (schema implícito). Uma linha com tipo conflitante é **rejeitada com erro** (`accept_partial`), e o resto do lote é gravado.
- ClickHouse: nada entra sem DDL. Um campo desconhecido é **descartado em silêncio por padrão** (`input_format_skip_unknown_fields=1` na 26.10, conferido no protótipo); com o ajuste em `0`, ele gera erro e o lote inteiro é recusado. Um valor de tipo errado sempre recusa o lote inteiro. As alternativas são o tipo `JSON` e o `Map`, ou um `ALTER TABLE`. Em compensação, a modelagem (`ORDER BY (site, device_id, time)`, `LowCardinality`, codecs `Delta`/`ZSTD`, `PARTITION BY` dia) é onde o ClickHouse fica muito à frente.

### 1.6. Cardinalidade
- Diagrama **`01e-cardinalidade`**.
- A história: no v1/v2 do InfluxDB, a alta cardinalidade era o gargalo do índice de séries (TSI). No v3, colunar, o problema muda de natureza: deixa de travar o índice, mas continua pesando no dicionário do Parquet, nos caches e na memória. No ClickHouse, não há "série": há colunas, e a cardinalidade pesa no `ORDER BY` e no `LowCardinality` (útil até ~10 mil valores distintos, contraproducente acima disso).

### 1.7. Além do motor
Uma tabela compacta, com um diagrama de escala.
- Diagrama **`01f-escala`**: ClickHouse distribuído (shards, réplicas, Keeper) × InfluxDB 3 Enterprise/Clustered (ingester, querier e compactor separados sobre object storage, ou seja, armazenamento e computação separados).
- **Licença e custo:** InfluxDB 3 Core (MIT/Apache 2) × Enterprise (comercial: compactação, retenção por tabela, réplicas de leitura, DELETE de linhas anunciado); ClickHouse (Apache 2, completo no open source) × ClickHouse Cloud.
- **Ecossistema:** Telegraf (centenas de plugins de entrada), Processing Engine em Python, LVC/DVC × materialized views, projections, dicionários, engines de integração (Kafka, S3).
- **Operação:** de quem é o trabalho? Zero DDL × um modelador que entende `ORDER BY`.

### 1.8. Como fazer um benchmark honesto (1 página)
- Medir o que se quer medir: o **gerador não pode ser o gargalo** (é por isso que o hub é uma máquina à parte; o experimento E0 prova isso).
- Aquecer antes de medir e repetir cada medida (3×, mediana).
- Relatar **p50, p95 e p99**, nunca só a média. Cuidado com a *coordinated omission*: o cliente que espera a resposta antes de mandar a próxima esconde a fila.
- Cache frio × quente: dizer qual dos dois está sendo medido.
- Configurações **padrão documentadas** nos dois bancos; todo desvio é declarado. (O lab do InfluxDB usava `WAL_FILES_PER_SNAPSHOT=10` por razões didáticas; aqui **não**.)
- Mesmo hardware, mesmos dados (gerados uma vez, com seed fixa, e carregados nos dois), mesma pergunta (as consultas são equivalentes linha a linha nos dois `.sql`).
- Por que benchmark de fornecedor engana: escolha da carga, do tuning e da edição.
- O próprio cliente de benchmark também precisa ser calibrado. No protótipo, um cliente HTTP assíncrono com 200 requisições lentas em voo virou o gargalo e inventou latências de 100 s, até ser trocado por uma thread por sensor.

### 1.9. Folha de previsões
Antes da prática, o aluno preenche a coluna "meu palpite" de `caderno/previsoes.md` para os experimentos E1–E10. Para cada um: *quem vence?*, *por quanto?*, *por quê (qual peça da arquitetura)?*

---

## 5. Parte II: prática (~2 h 30)

### 5.1. Ambiente

- Diagrama **`02a-topologia`**: três EC2 `m5.xlarge` na mesma subnet e na mesma AZ.

| Instância | Conteúdo | Portas |
|---|---|---|
| `lab-bench-clickhouse-<data-hora>` | `clickhouse/clickhouse-server` (versão fixada, mesma do lab colunar) + `node_exporter` | 8123/9000/9100 **só para o SG do lab** |
| `lab-bench-influxdb-<data-hora>` | `influxdb:3-core` (versão fixada, 3.12) + `node_exporter` | 8181/9100 **só para o SG do lab** |
| `lab-bench-hub-<data-hora>` | imagem do hub (code-server, harness, `clickhouse-client`, `influxdb3`, DuckDB) + Grafana + Prometheus | 8080 (IDE), 3000 (Grafana) e 22 públicos |

- O `launch-lab.sh` cria **primeiro** as duas máquinas de banco, lê os IPs privados e então cria o hub, passando `CLICKHOUSE_HOST` e `INFLUXDB_HOST` no user-data. O aluno só abre o hub. O Security Group permite tráfego entre as instâncias do próprio grupo (regra autorreferenciada).
- **Retomando o laboratório:** o aluno liga as três instâncias. Os IPs **privados** não mudam ao parar e ligar, então o hub continua achando os bancos; só o IP público do hub muda.
- Os bancos rodam **com as configurações padrão**, cada um com a máquina inteira para si. CPU e RAM são observados pelo `node_exporter` de cada máquina, que mostra o servidor inteiro, sem a concorrência de outro processo. Essa é a vantagem da topologia de 3 máquinas.
- **Custo de referência:** 3 × `m5.xlarge` em us-east-1 dá cerca de US$ 0,58/h, ou cerca de US$ 2,30 numa aula de 4 h por aluno, mais os volumes EBS (a validar no Learner Lab).

### 5.2. O harness

- Diagrama **`02b-harness`**: `bench gen` → Parquet no hub → `bench load` → os dois bancos; `bench produce` (tempo real) em paralelo; Prometheus raspando os `node_exporter`; Grafana lendo o Prometheus, os dois bancos e os CSV de `results/`.
- Uma CLI só, para o aluno não precisar de Python:
  ```
  bench gen                 # gera os datasets (uma vez)
  bench run e01             # roda um experimento: imprime a tabela resumo e grava results/e01-*.csv
  bench produce --rate 5000 # produtor contínuo (background), mesmo fluxo para os dois bancos
  bench reset clickhouse    # volta um banco ao estado inicial
  ```
- **Mesmos dados:** `bench gen` grava o dataset em Parquet com seed fixa; o `load` serializa *o mesmo* dataset no formato recomendado de cada banco (Line Protocol para o InfluxDB, `RowBinary`/Native via HTTP para o ClickHouse). Os payloads são pré-serializados em memória, para o cliente só fazer POST.
- **Em sequência:** em cada experimento, o harness mede um banco e depois o outro (nunca os dois ao mesmo tempo), para não dividir a capacidade do hub. A ordem alterna entre repetições.
- Bibliotecas: `clickhouse-connect`, `httpx` (InfluxDB `/api/v3/write_lp` e `/api/v3/query_sql`), `pyarrow`, `numpy`, multiprocessing para os clientes concorrentes. Saída sempre com p50/p95/p99.

### 5.3. Os dados

**Telemetria IoT (carga principal)** — measurement/tabela `telemetria`
- Tags/dimensões: `site` (10), `modelo` (5), `device_id` (500 na carga base).
- Fields: `temperatura`, `umidade`, `vibracao`, `bateria` (float).
- Histórico: 500 devices × 30 dias × 1 ponto a cada 2 min ≈ **10,8 milhões de linhas**, com sazonalidade diária e ruído, para os codecs terem o que comprimir.
- Ao vivo: `bench produce` mantém os 500 devices escrevendo a cada segundo durante a aula.

**Pedidos (contraponto)** — `pedidos` + dimensão `clientes`
- Reaproveita o domínio dos labs anteriores: pedidos com `produto`, `departamento`, `pais`, `cliente_id`, `quantidade`, `preco`; ~5 milhões de linhas em 30 dias.
- A dimensão `clientes` reaproveita o `clientes.csv.gz` (14.038 clientes) do lab colunar. É o JOIN do experimento E9.
- Mensagem: **eventos de negócio** têm forma diferente de **telemetria**, e o mesmo teste dá vencedores diferentes.

**ClickHouse ingênuo × ajustado**
```sql
-- ingênuo: "do jeito óbvio"
CREATE TABLE telemetria_ingenua (
  time DateTime64(9), site String, modelo String, device_id String,
  temperatura Float64, umidade Float64, vibracao Float64, bateria Float64
) ENGINE = MergeTree ORDER BY time;

-- ajustado: boas práticas da documentação para séries temporais
CREATE TABLE telemetria (
  time        DateTime64(9)          CODEC(Delta, ZSTD),
  site        LowCardinality(String),
  modelo      LowCardinality(String),
  device_id   String,
  temperatura Float64                CODEC(ZSTD),
  umidade     Float64                CODEC(ZSTD),
  vibracao    Float64                CODEC(ZSTD),
  bateria     Float64                CODEC(ZSTD)
) ENGINE = MergeTree
PARTITION BY toDate(time)
ORDER BY (site, device_id, time);
```
Há uma terceira tabela, `telemetria_gorilla`, igual à ajustada mas com `CODEC(Gorilla, ZSTD)` nos floats, a "receita" de muitos guias. No protótipo ela ficou **maior que a ingênua** (18,8 × 18,0 B/ponto; a ajustada, 10,7), porque os floats desta telemetria são ruidosos e arredondados. É a pegadinha do E1.
No InfluxDB não há o que ajustar no schema, e essa já é uma das conclusões.

### 5.4. Trilha principal (em aula)

Formato de cada experimento no README: **Pergunta → Seu palpite (no caderno) → Comando → O que observar → Por que isso acontece** (com referência ao diagrama da Parte I). Os tempos incluem a discussão.

| # | Experimento | Dados | Tempo |
|---|---|---|---|
| E0 | Calibração: o gerador não é o gargalo | — | 5 min |
| E1 | Carga histórica em lote + disco e compressão (ingênuo × ajustado) | telemetria | 15 min |
| E2 | Escrita pequena e frequente | telemetria | 15 min |
| E3 | Frescor: escrevi, quando consigo ler? | telemetria | 10 min |
| E4 | Schema-on-write: chegou uma tag nova | telemetria | 10 min |
| E5 | Cardinalidade em degraus (1 mil → 100 mil séries) | telemetria | 15 min |
| E6 | Último valor por série | telemetria | 10 min |
| E7 | Dashboard recente com painéis concorrentes | telemetria + produtor ao vivo | 15 min |
| E8 | Histórico longo (30 dias) | telemetria | 15 min |
| E9 | SQL analítico com JOIN | pedidos × clientes | 15 min |
| E10 | Retenção e deleção (demonstração) | telemetria | 5 min |

CPU e RAM ficam **sempre** visíveis no dashboard "Recursos" do Grafana (os dois servidores lado a lado), e cada experimento registra o pico e a média no CSV.

#### E0. Calibração
- **Pergunta:** quantos pontos por segundo o hub consegue *enviar* se o banco respondesse instantaneamente?
- **Como:** o harness envia os payloads pré-serializados para um endpoint nulo no próprio hub.
- **O que observar:** a capacidade do gerador precisa ficar bem acima do que os bancos vão atingir. Se não ficar, qualquer número de ingestão estaria medindo o Python, não o banco.

#### E1. Carga histórica em lote + disco
- **Pergunta:** quanto tempo leva para carregar 10,8 milhões de linhas, e quanto ocupam em disco?
- **Como:** `bench run e01` carrega, em sequência, `telemetria_ingenua`, `telemetria_gorilla`, `telemetria` (ajustada) e o InfluxDB, com lotes de 10 mil linhas e 16 clientes. Mede `system.parts` no ClickHouse; no InfluxDB, `system.parquet_files` **só depois do snapshot**: logo após a carga, os dados ainda estão no buffer e no WAL (2,4 GiB de RAM e 795 MB de WAL para 10,8 milhões de pontos).
- **Protótipo (m5.xlarge):** ClickHouse com 1,0 a 1,45 milhão de pontos/s; InfluxDB com 0,16 milhão, porque cada lote espera ~1 s pelo flush do WAL e a vazão fica em clientes × lote / s, com o servidor a 34 % de CPU.
- **O que observar:** pontos/s; **bytes por ponto** nos quatro casos; a diferença do ClickHouse ingênuo para o ajustado (efeito de `ORDER BY` e `Delta`) e o tiro pela culatra do `Gorilla`; o InfluxDB, sem ninguém configurar nada, fica no patamar do ClickHouse ingênuo (19,0 B/ponto).
- **Por quê:** compressão colunar depende de **ordem**. O `ORDER BY (site, device_id, time)` deixa valores parecidos lado a lado; o ingênuo, ordenado só por tempo, mistura devices.

#### E2. Escrita pequena e frequente
- **Pergunta:** e se 200 sensores mandarem **um ponto por requisição**, cada um uma vez por segundo, como na vida real?
- **Como:** 1 a 3 min de carga, com 10 s de aquecimento, em três variações para o ClickHouse (`async_insert=0`; o padrão `async_insert=1, wait_for_async_insert=1`; `wait_for_async_insert=0`) e duas para o InfluxDB (padrão; `no_sync=true`). Cada sensor é uma thread com a própria conexão. O harness registra duas latências: **confirmação** (envio → resposta) e **atraso** (instante planejado → resposta).
- **O que observar (protótipo):** ClickHouse síncrono com p50 de 5 ms, mas CPU de 55 % (merges) e até 40 parts por partição, sem chegar perto de derrubar; o padrão async com 118 ms e 16 % de CPU; InfluxDB padrão com confirmação de ~1 s e um atraso que **nunca se recupera** (o sensor fica preso ao ciclo do flush: coordinated omission ao vivo); com `no_sync`, 0,9 ms.
- **Por quê:** os dois agrupam escritas. A diferença é **onde** (WAL × parts) e **quem decide** (padrão do produto × configuração do cliente). E a troca é sempre a mesma: latência × durabilidade.

#### E3. Frescor (write→read)
- **Pergunta:** depois que a escrita foi confirmada, em quanto tempo o ponto aparece numa consulta?
- **Como:** o harness escreve um ponto-marcador e consulta em laço até vê-lo, 100 repetições por variação de E2.
- **O que observar:** no InfluxDB, o ponto está visível logo após a confirmação, **sem ter virado Parquet**. É aqui que a premissa "Parquet = lento" cai. No ClickHouse síncrono, também imediato; com `async_insert` sem espera, só depois do flush do buffer.
- **Por quê:** diagrama 01b. O dado quente do InfluxDB vive no buffer Arrow em memória.

#### E4. Schema-on-write
- **Pergunta:** o firmware novo dos sensores passou a mandar `pressao` (field novo) e `firmware` (tag nova). E um device com defeito manda `temperatura="erro"`.
- **Como:** o produtor muda o formato no meio do fluxo.
- **O que observar:** o InfluxDB cria as colunas sozinho e rejeita **só** as linhas com tipo errado, com mensagem clara. O ClickHouse, **no padrão**, aceita e **descarta `firmware` e `pressao` em silêncio** (`input_format_skip_unknown_fields=1`), e recusa o lote inteiro por causa do `temperatura="erro"`. Com o ajuste em `0`, o campo novo também derruba o lote. A correção exige `ALTER TABLE ADD COLUMN` (ou modelar com `JSON`).
- **Por quê:** 1.5. Flexibilidade × contrato. Descarte silencioso é o pior dos mundos, e o aluno precisa ver isso acontecer.

#### E5. Cardinalidade em degraus
- **Pergunta:** o mesmo volume de pontos (1 h de dados), mas com 1 mil e depois 100 mil `device_id` distintos.
- **Como:** carga dos dois degraus em bancos/tabelas novos; medir ingestão, RAM do servidor, disco, `GROUP BY device_id` na última hora e o tamanho do Last Value Cache.
- **O que observar:** como cada um degrada (ou não); `LowCardinality(device_id)` deixando de compensar no ClickHouse; o custo de memória do cache no InfluxDB. O degrau de 1 milhão fica nos extras.
- **Por quê:** 1.6.

#### E6. Último valor por série
- **Pergunta:** qual é o estado atual de cada um dos 500 devices?
- **Como:** InfluxDB com Last Value Cache (`influxdb3 create last_cache`, consulta via `last_cache()`) e sem cache; ClickHouse com `argMax(..., time) GROUP BY device_id` e com uma materialized view `AggregatingMergeTree`/`ReplacingMergeTree` de estado atual.
- **O que observar:** latência p50/p99 das quatro variações. O LVC é um recurso pronto para essa pergunta; no ClickHouse, a resposta rápida existe, mas é **modelada**.
- **Por quê:** 1.4 e 1.5. É o "dashboard de sala de controle", o terreno natural de um banco de séries temporais.

#### E7. Dashboard recente concorrente
- **Pergunta:** 4 painéis (média por site a cada 10 s nos últimos 15 min; máximo de vibração por modelo na última hora; contagem de pontos por minuto; top 10 devices mais quentes) atualizados por 10 e depois 50 usuários simultâneos.
- **Como:** com o `bench produce` escrevendo ao vivo nos dois, o harness simula os usuários com o mesmo intervalo de atualização; `date_bin` × `toStartOfInterval`.
- **O que observar:** p95/p99 e consultas por segundo nos dois níveis de concorrência; CPU dos servidores. O mesmo dashboard também fica montado no Grafana, para o aluno ver os dois bancos alimentando painéis idênticos.
- **Por quê:** dado recente: memória (InfluxDB) × parts recentes ainda não fundidas (ClickHouse).

#### E8. Histórico longo
- **Pergunta:** média diária por site nos **30 dias**.
- **Como:** InfluxDB Core em três estados: histórico ainda no buffer (antes do snapshot); em Parquet com a configuração padrão; em Parquet com `--query-file-limit 5000` (o servidor é reiniciado com a flag). ClickHouse nas três tabelas.
- **O que observar (protótipo, m5.xlarge):** no buffer, **177 s**, porque a deduplicação sobre 4.320 janelas não se divide e roda em 1 vCPU. Em Parquet com o padrão, **recusa** (`Query would scan 432 Parquet files`). Com o limite aumentado, **1,5 s**. ClickHouse com 0,41 a 0,46 s em qualquer DDL. Contar os arquivos: `system.parquet_files` (4.320) × `system.parts` (8 a 111).
- **Pré-requisito:** o histórico precisa estar persistido. O `launch-lab.sh` carrega os 30 dias no boot, e o snapshot forçado (1 h) acontece durante a Parte I.
- **Por quê:** 1.4 e 1.7. No Core, isso é limite **da edição**. As saídas reais são o compactor do Enterprise ou o *downsampling* em outra base (por exemplo, com um plugin da Processing Engine). Discussão: "o Core é um banco de dados recentes".

#### E9. SQL analítico com JOIN
- **Pergunta:** receita por UF e por semana, os 10 clientes que mais compraram e o percentil 95 do ticket, juntando `pedidos` com `clientes`.
- **Como:** no ClickHouse, `JOIN` e a mesma consulta com dicionário (`dictGet`); no InfluxDB, `clientes` precisa ser gravada **como série temporal** (cada cliente vira um ponto com timestamp) para existir numa tabela, e o JOIN roda no DataFusion.
- **O que observar:** o InfluxDB 3 *consegue* (SQL completo, window functions), mas modelar uma dimensão como série é desajeitado, e o desempenho mostra quem foi feito para isso.
- **Por quê:** "generalista" de fato: o ClickHouse é um banco analítico com séries temporais dentro, e o InfluxDB, um banco de séries temporais com SQL por cima.

#### E10. Retenção e deleção (demonstração)
- **Como:** no InfluxDB Core, criar uma base com retenção (alterável depois, aplicada na consulta: aumentar a retenção faz pontos antigos reaparecerem), tentar apagar um intervalo (não há DELETE de linhas no Core, só `delete table`/`delete database`). No ClickHouse, `ALTER TABLE … MODIFY TTL`, `DROP PARTITION` (instantâneo) e `DELETE FROM` (lightweight delete).
- **O que observar:** o ciclo de vida do dado é um requisito de primeira classe (LGPD, custo), e as duas ferramentas oferecem coisas muito diferentes.

### 5.5. Para ir além (extras, mesmo harness)

| # | Extra | O que mostra |
|---|---|---|
| X1 | Cardinalidade: degrau de 1 milhão de séries | onde cada um quebra; memória do LVC |
| X2 | Formato aberto / lake | DuckDB lendo o Parquet do InfluxDB direto do disco, sem o banco no ar; ClickHouse exportando para Parquet (`INTO OUTFILE … FORMAT Parquet`) ou S3. Discussão: lock-in, lake, object store |
| X3 | E6–E8 com `pedidos` | os mesmos testes em eventos de negócio, com outra leitura dos resultados |
| X4 | Varredura de tamanho de lote | pontos/s × tamanho do lote (1, 10, 100, 1 mil, 10 mil, 100 mil) nos dois; o "joelho" da curva |
| X5 | Cache frio × quente | `SYSTEM DROP MARK CACHE`/`UNCOMPRESSED CACHE`, `drop_caches` do SO e reinício do InfluxDB; quanto da latência é disco |

### 5.6. Fechamento: matriz de decisão + estudo de caso (~25 min)

1. O aluno preenche a **matriz de decisão** de `caderno/previsoes.md`: para cada critério (quem modela, padrão de escrita, frescor, estado atual, dashboard recente, histórico longo, JOIN/analítico, cardinalidade, ciclo de vida, formato aberto, edição e licença), anota **qual experimento** dá a evidência e **para que lado** ela aponta.
2. Compara com o palpite que deu no início e com a resposta que daria à pergunta da seção 1.1.
3. Escolhe **um** dos cinco casos da seção 6 e escreve meia página defendendo a escolha (ou a combinação dos dois), citando os próprios números.

---

## 6. Estudos de caso (desafio final)

Cada caso tem números, restrições e uma "pegadinha" que puxa para um lado sem decidir sozinha.

1. **Frota de caminhões.** 50 mil veículos mandam GPS + telemetria a cada 5 s por rede celular instável (escritas pequenas, atrasadas, fora de ordem). A central quer o mapa "onde está cada caminhão agora" e alertas em segundos; a auditoria quer 2 anos de histórico. *Pegadinha:* estado atual (LVC) × histórico longo (Core). Possível resposta híbrida: InfluxDB para o quente e Parquet/lake ou ClickHouse para o histórico.
2. **Observabilidade de microsserviços.** 2 mil pods, métricas com labels de alta cardinalidade (`pod`, `endpoint`, `status`), retenção de 15 dias, SREs usando Grafana, picos durante incidentes. *Pegadinha:* cardinalidade e consultas ad hoc durante o incidente; equipe pequena.
3. **Analytics de e-commerce em tempo real.** Pedidos, carrinhos e cliques, cruzados com catálogo e clientes; o time de BI escreve SQL com JOINs; painéis de receita por região atualizados a cada minuto; 3 anos de histórico. *Pegadinha:* parece "tempo real", mas a forma é analítica.
4. **IoT industrial.** 2 mil sensores a 1 Hz numa planta, coletados via Telegraf (OPC-UA/Modbus); equipe de automação sem DBA; só 7 dias online, mas os cientistas de dados querem o histórico no data lake para treinar modelos. *Pegadinha:* zero DDL, schema que muda com o equipamento, formato aberto.
5. **SaaS com dashboards para clientes.** Plataforma multi-tenant em que milhares de usuários consultam métricas de uso dos últimos 12 meses, com filtros arbitrários e muita concorrência. *Pegadinha:* concorrência analítica + histórico longo + isolamento por tenant.

---

## 7. Plano de aula (~3 h 40)

| Tempo | Bloco |
|---|---|
| 0:00–0:10 | Abertura, a pergunta, **disparar o `launch-lab.sh`** (as máquinas sobem durante a parte conceitual) |
| 0:10–1:00 | Parte I conceitual (1.2 a 1.9) |
| 1:00–1:10 | Acesso ao hub, `bench gen`, E0 |
| 1:10–1:20 | Intervalo (enquanto o E1 carrega) |
| 1:20–3:15 | E1 a E10 |
| 3:15–3:40 | Matriz de decisão + estudo de caso |

Se a turma atrasar, **E10 e E5 são os primeiros a ir para casa**: E10 é demonstração, e o E5 tem o seu complemento em X1.

---

## 8. Diagramas

Mesmo padrão do `mysql-rowstore-demo`: `.excalidraw` + `.svg` com o mesmo nome, alt text descritivo no README, tabela arquivo → seção em `diagramas/README.md`. **Todos prontos** (22/11/2026), gerados por código em `diagramas/gerador/`. Paleta: azul `#1971c2`/`#d0ebff` para o ClickHouse; para o InfluxDB, roxo `#6741d9`/`#e5dbff` (proposto, para os dois nunca se confundirem); amarelo `#fff9db` para destaques; cinza `#868e96` para o que "não existe no Core".

| Arquivo | Seção | Conteúdo |
|---|---|---|
| `01a-dois-colunares` ✅ | 1.2 | part do ClickHouse × arquivo Parquet, lado a lado |
| `01b-caminho-da-escrita` ✅ | 1.3 | `async_insert` → parts → merges × WAL → buffer → snapshot → Parquet |
| `01c-caminho-da-leitura` ✅ | 1.4 | índice esparso e granules × buffer + poda de arquivos por tempo + LVC |
| `01d-quem-modela` ✅ | 1.5 | a mesma linha chegando nos dois: aceita/cria coluna × erro/descarte |
| `01e-cardinalidade` ✅ | 1.6 | 1 mil × 100 mil séries: o que cresce em cada um |
| `01f-escala` ✅ | 1.7 | ClickHouse distribuído × InfluxDB 3 Enterprise sobre object store |
| `02a-topologia` ✅ | 5.1 | as 3 EC2, portas, Security Group, quem fala com quem |
| `02b-harness` ✅ | 5.2 | gen → load/produce → bancos; Prometheus/Grafana |
| `03-matriz` ✅ | 5.6 | visão final: os cinco eixos e os experimentos que os sustentam |

---

## 9. Riscos e pontos a validar no protótipo

1. **AWS Academy:** confirmar que o Learner Lab permite **3 × `m5.xlarge`** simultâneas (12 vCPU) e o custo por aluno. Fallback no `launch-lab.sh`: `m5.large` para o hub.
2. ~~**Backfill no InfluxDB Core**~~ **Validado no protótipo:** a carga leva ~70 s com 16 clientes e fica em memória (2,4 GiB) até o snapshot forçado de 1 h, que grava 4.320 arquivos em ~8 s. Decisão: carregar o histórico no boot. Detalhes em `prototipo/RESULTADOS.md`.
3. **Defaults conferidos** no ClickHouse 26.10.4.207 (`async_insert=1`, `wait_for_async_insert=1`, espera adaptativa de 50 a 200 ms, `parts_to_delay_insert=1000`, `parts_to_throw_insert=3000`, `index_granularity=8192`) e no InfluxDB 3.12.3 (`--wal-flush-interval 1s`, `--gen1-duration 10m`, `--wal-files-per-snapshot 600`, `--force-snapshot-max-age 1h`, `--force-snapshot-mem-size 50%`; `--query-file-limit` 432 confirmado pela mensagem de erro, embora a ajuda não mostre o valor).
4. ~~**E2 com INSERT síncrono**~~ **Validado:** a 200 inserts/s, o pico foi de 40 parts por partição, com a CPU a 55 %; o servidor não cai. Para mostrar "too many parts", é preciso mais carga (vira extra).
5. **Grafana lendo CSV:** usar o plugin Infinity (lendo `results/` servido por HTTP no hub), ou gravar os resultados no Prometheus via pushgateway. A decisão sai no protótipo; a mais simples vence.
6. **JOIN no InfluxDB (E9):** validar a modelagem de `clientes` como série e o desempenho do DataFusion com 14 mil clientes, para o experimento não virar "não roda".
7. **Fairness do formato de ingestão:** cada banco usa o formato recomendado (Line Protocol × RowBinary). Registrar no README; se a diferença de parsing pesar, X4 pode incluir o ClickHouse com `JSONEachRow`.

---

## 10. Próximos passos sugeridos

1. Você revisa esta proposta e o diagrama-amostra (estilo, paleta, nível de detalhe).
2. ~~Protótipo do harness + E1/E2/E8 numa EC2 real~~ **Feito em 22/11/2026** (conta pessoal, US$ 1,26): veja `prototipo/RESULTADOS.md`. O risco 1 (limites do Academy) continua aberto.
3. ~~Diagramas restantes~~ **Feito** (os nove em `diagramas/`).
4. ~~README completo, `launch-lab.sh`, imagem do hub, `compose.yaml`~~ **Feito** (testado localmente; falta o ensaio do `launch-lab.sh` na AWS e publicar a imagem do hub no `ghcr.io`).
5. Ensaio da aula cronometrado.
