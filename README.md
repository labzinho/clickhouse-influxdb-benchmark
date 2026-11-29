# ClickHouse × InfluxDB 3: benchmark e caso de uso
Author: Prof. Barbosa<br>
Contact: infobarbosa@gmail.com<br>
Github: [infobarbosa](https://github.com/infobarbosa)

> **Em construção.** O laboratório está completo e foi ensaiado de ponta a ponta com o `launch-lab.sh` em 23 e 24/11/2026: E0 a E10 e os extras X1 a X5 rodaram nas três EC2, e as saídas esperadas deste README são as desse ensaio.
>
> **Planeje a aula pelo relógio:** o E8 precisa da base `historico` já persistida em Parquet, o que acontece ~1 h depois do boot (seção [E1.2](#e1-carga-histórica-em-lote--disco)). Suba o ambiente no início da aula e chegue ao E8 depois disso.

## Objetivo
Comparar, **nas mesmas condições e com os mesmos dados**, o [ClickHouse](https://clickhouse.com) e o [InfluxDB 3 Core](https://docs.influxdata.com/influxdb3/core/), e descobrir com os próprios números **para qual caso de uso cada um é a melhor escolha**.

O laboratório parte de uma pergunta que aparece em toda turma:

> *"Se o ClickHouse opera em baixa latência e o InfluxDB armazena os dados em Parquet, não há motivo para usar o InfluxDB para séries temporais: o ClickHouse é mais generalista e também aguenta alta demanda de ingestão e de consulta em tempo real."*

Ao final você terá:
1. Visto o **caminho da escrita** e o **caminho da leitura** de cada banco, e previsto a partir deles como cada um reage a uma carga;
2. Medido que o dado recente do InfluxDB 3 **não é lido do Parquet**, e que num histórico longo o Parquet pode ser **mais rápido** que a memória;
3. Visto o ClickHouse **ingênuo** perder para o **ajustado**, e uma "boa prática" de compressão sair pela culatra;
4. Esbarrado nos limites do **InfluxDB 3 Core** e separado o que é limite do produto do que é limite da edição;
5. Conduzido um benchmark honesto: gerador que não é gargalo, aquecimento, repetições e percentis;
6. Montado uma **matriz de decisão** com evidências e defendido uma escolha num estudo de caso.

> **Pré-requisitos recomendados:** os laboratórios [clickhouse-columnstore-demo](https://github.com/labzinho/clickhouse-columnstore-demo) e [influxdb-timeseries-demo](https://github.com/labzinho/influxdb-timeseries-demo). A Parte I traz uma revisão curta de cada um.

### Como este laboratório funciona
Cada experimento segue o mesmo roteiro: **pergunta → seu palpite → comando → o que observar → por quê**. Antes de rodar o comando, **anote o seu palpite** em [`caderno/previsoes.md`](caderno/previsoes.md). Errar o palpite é parte do método: é ali que a arquitetura de cada banco se revela.

| Bloco | Duração |
|---|---|
| A pergunta + disparar o `launch-lab.sh` (as máquinas sobem enquanto você lê a Parte I) | 10 min |
| Parte I: conceitos | 50 min |
| Acesso ao hub, `bench gen`, E0 | 10 min |
| E1 a E10 | ~2 h |
| Matriz de decisão + estudo de caso | 25 min |

---

## 0. A pergunta

Antes de qualquer coisa, abra [`caderno/previsoes.md`](caderno/previsoes.md) e responda, em três linhas, à pergunta do início **como você responderia hoje**. Você vai voltar a ela no final.

Agora já pode disparar o ambiente (seção [Ambiente](#ambiente), passos 1 e 2): as três máquinas levam alguns minutos para subir e carregar o histórico, e esse tempo é aproveitado na Parte I.

---

# Parte I: conceitos

## 1.1. Dois bancos colunares

O **ClickHouse** é um banco analítico colunar de uso geral. Os dados ficam em tabelas `MergeTree`: cada `INSERT` (ou cada lote agrupado pelo servidor) vira uma **part** imutável, com um arquivo por coluna, e partes pequenas são **fundidas** em partes maiores em segundo plano. Quem define a ordem física das linhas, as partições, os tipos e a compressão é você, no `CREATE TABLE`.

O **InfluxDB 3** é um banco de séries temporais reescrito sobre o *stack FDAP* (Flight, DataFusion, Arrow, Parquet). Você escreve em **Line Protocol** (`medição,tag=valor field=valor timestamp`), sem `CREATE TABLE`: tabelas e colunas nascem da escrita. O dado recente fica em memória (Apache Arrow) e é persistido em arquivos **Parquet**. A edição **Core** é open source e roda num nó só; a **Enterprise** acrescenta compactação, alta disponibilidade e outros recursos.

![Dois painéis lado a lado. À esquerda, uma part do ClickHouse: um diretório com um arquivo .bin por coluna (time, site, device_id, temperatura, umidade), cada coluna dividida em granules de 8.192 linhas, e um primary.idx com uma marca por granule, chamado de índice esparso. À direita, um arquivo Parquet do InfluxDB 3 cobrindo uma janela de 10 minutos: dois row groups, cada um com column chunks por coluna, e um footer com schema e mínimo e máximo de cada chunk. Na nota: os dois são colunares, comprimidos coluna a coluna, imutáveis e ordenados; o ClickHouse usa formato próprio e faz merges, o Parquet é aberto e, no Core, nunca é compactado.](diagramas/01a-dois-colunares.svg)

> **Os dois são colunares e imutáveis em disco.** "Colunar" não é o que os diferencia. O que diferencia é **quem ordena** os dados, **quem junta** os arquivos pequenos e **quem mais** consegue ler esses arquivos.

## 1.2. O caminho da escrita

![Dois fluxos. ClickHouse: o cliente faz INSERT, o async_insert (padrão na versão 26) agrupa as escritas num buffer de 50 a 200 ms, cada flush vira uma part nova e imutável, e merges em segundo plano produzem parts maiores; com async_insert igual a zero, cada INSERT vira uma part diretamente. InfluxDB 3 Core: o cliente envia Line Protocol, o WAL faz flush a cada 1 segundo e só então confirma a escrita, o dado passa a um buffer em memória Apache Arrow já consultável, um snapshot acontece com 600 arquivos de WAL, 1 hora ou 50% da RAM, e grava um arquivo Parquet por janela de 10 minutos; a compactação existe só no Enterprise. Uma consulta lê o dado quente do buffer e o frio do Parquet.](diagramas/01b-caminho-da-escrita.svg)

- **ClickHouse.** Cada part nova custa caro (arquivos, merges), então o ClickHouse quer **lotes**. Desde as versões recentes, o próprio servidor agrupa escritas pequenas: `async_insert=1` vem **ligado por padrão** e espera de 50 a 200 ms para juntar INSERTs antes de gravar uma part. Com `async_insert=0`, cada INSERT vira uma part e fica visível assim que retorna.
- **InfluxDB 3.** A escrita vai para o **WAL**, que é gravado a cada **1 s**; por padrão, a resposta ao cliente só sai **depois** desse flush (com `no_sync=true`, sai antes, sem garantia de durabilidade). Daí em diante o dado já é consultável num **buffer em memória**. Ele só vira Parquet no **snapshot**, que acontece quando o WAL acumula 600 arquivos (cerca de 10 min de escrita contínua), quando o dado mais antigo não persistido completa 1 h, ou quando o buffer chega a 50 % da RAM. Cada arquivo Parquet cobre uma janela de 10 min (`gen1-duration`). No Core, **ninguém compacta** esses arquivos depois.
- **O ponto central:** os dois **agrupam escritas**. A diferença é **onde** (buffer do `async_insert` × WAL) e **a que custo** de latência e durabilidade. O experimento E2 mede isso.

## 1.3. O caminho da leitura

![Dois fluxos de leitura para a mesma consulta, média de temperatura do site 03 na última hora. ClickHouse: primeiro poda partições por dia, depois usa o índice esparso para achar as marcas do ORDER BY e lê só os granules e só as colunas da consulta; uma faixa de granules mostra poucos lidos e a maioria pulados. Nota: o ORDER BY decide quais consultas são baratas. InfluxDB 3 Core: a consulta lê o buffer em memória e os arquivos Parquet podados por tempo, e o DataFusion junta, ordena e deduplica por série e tempo; se a consulta precisar de mais de 432 arquivos, é recusada. À parte, last_cache lê o Last Value Cache, o último valor de cada série em memória. Nota com números do ensaio em r5.large: 30 dias levaram cerca de 1 s no ClickHouse, 182 s no InfluxDB com tudo no buffer, recusa com o limite padrão e 2,5 s com limite de 5 mil arquivos.](diagramas/01c-caminho-da-leitura.svg)

- **ClickHouse:** poda de **partições**, depois o **índice esparso** (uma marca a cada 8.192 linhas, os *granules*) localiza o trecho, e só os granules e as colunas necessárias são lidos. O `ORDER BY` da tabela decide quais consultas são baratas.
- **InfluxDB 3:** a consulta junta o **buffer em memória** com os **arquivos Parquet** da janela pedida (podados por tempo) e deduplica pontos repetidos (mesma série e mesmo timestamp). O Core recusa consultas que precisariam abrir mais de **432 arquivos** (`--query-file-limit`): com janelas de 10 min, isso é cerca de 72 h. Para "qual é o valor atual de cada série?", existe o **Last Value Cache**, que responde direto da memória.

## 1.4. Quem modela?

![Um firmware novo passa a mandar a tag firmware e o field pressao, e um device com defeito manda temperatura igual a erro. No InfluxDB 3, em verde: firmware e pressao viram colunas novas sozinhas, e só a linha com tipo errado é rejeitada, com mensagem clara, enquanto o resto do lote é gravado; em amarelo, o outro lado: um erro de digitação também vira coluna. No ClickHouse, em vermelho: no padrão, input_format_skip_unknown_fields igual a 1, os campos novos são aceitos e descartados em silêncio, e o valor de tipo errado faz o lote inteiro ser recusado; em verde, a correção: ALTER TABLE ADD COLUMN ou o tipo JSON, com tipos, ORDER BY e codecs sob controle do modelador.](diagramas/01d-quem-modela.svg)

- **InfluxDB:** o schema **nasce da escrita**. Fontes heterogêneas e que mudam sem aviso entram sem ninguém escrever DDL. O preço: um erro de digitação também vira coluna.
- **ClickHouse:** o schema vem **antes**, no DDL. Um campo que não existe na tabela é **descartado em silêncio por padrão**, e um valor de tipo errado recusa o lote inteiro. Em troca, quem modela escolhe `ORDER BY`, partições, tipos e codecs, e é isso que põe o ClickHouse muito à frente em disco e em consultas analíticas.

## 1.5. Cardinalidade

![Mesmo volume de pontos, de mil para 100 mil séries. No InfluxDB 3: o Last Value Cache e o Distinct Value Cache crescem 100 vezes; o dicionário de device_id em cada Parquet cresce e a compressão piora; e, como história, o índice de séries TSI do v1 e do v2, que era o gargalo, não existe mais no v3. No ClickHouse: o índice primário esparso não cresce; LowCardinality compensa até cerca de 10 mil valores distintos e atrapalha acima disso; com menos pontos seguidos por série, a compressão piora; por isso a tabela ajustada usa String para device_id. Nos dois, GROUP BY device_id monta uma tabela com 100 mil chaves na memória.](diagramas/01e-cardinalidade.svg)

"Série" é uma combinação única de tags (aqui, `site`, `modelo` e `device_id`). Nas versões 1 e 2 do InfluxDB, a alta cardinalidade estourava o índice de séries; no 3, colunar, o problema muda de natureza: deixa de travar um índice, mas continua pesando em caches, dicionários e compressão. No ClickHouse não existe "série": existem colunas, e a cardinalidade pesa no `ORDER BY` e no `LowCardinality`.

## 1.6. Além do motor

![Dois modelos de escala. ClickHouse open source: o cliente entra por uma tabela Distributed em qualquer nó, que distribui entre shards, cada um com réplicas MergeTree em disco local, coordenadas pelo ClickHouse Keeper; nota: armazenamento e computação juntos em cada nó, e o ClickHouse Cloud os separa com SharedMergeTree. InfluxDB 3 Enterprise: nós de ingestão com WAL e buffer e nós de consulta com caches, sobre um object store compartilhado com Parquet, WAL e catálogo, mais um compactor e a Processing Engine em Python. Em cinza: o InfluxDB 3 Core é um nó só, sem compactor e sem réplica de leitura.](diagramas/01f-escala.svg)

| | ClickHouse | InfluxDB 3 |
|---|---|---|
| **Licença** | Apache 2.0, completo no open source; ClickHouse Cloud como serviço | Core: MIT/Apache 2.0, um nó, até 5 bases. Enterprise (comercial): compactação, vários nós |
| **Ecossistema** | materialized views, projections, dicionários, engines de integração (Kafka, S3, Parquet) | Telegraf (centenas de plugins de entrada), Processing Engine em Python, Last/Distinct Value Cache |
| **Operação** | alguém precisa entender `ORDER BY`, partições e codecs | zero DDL; o trabalho está em retenção, cardinalidade e edição |
| **Formato em disco** | próprio (MergeTree) | aberto (Parquet), legível por DuckDB, Spark, pandas |

## 1.7. Como fazer um benchmark honesto

- **O gerador não pode ser o gargalo.** Por isso o gerador de carga roda numa máquina à parte, e o experimento E0 prova que ele envia muito mais do que os bancos recebem.
- **O próprio cliente de benchmark precisa ser calibrado.** No protótipo deste lab, um cliente HTTP assíncrono com 200 requisições lentas ao mesmo tempo virou o gargalo e "mediu" latências de 100 s que o banco nunca teve.
- **Aqueça antes de medir, repita e relate percentis** (p50, p95, p99), nunca só a média.
- **Cuidado com a *coordinated omission*:** um cliente que espera a resposta antes de mandar a próxima esconde a fila. Por isso o E2 mede duas latências: a de confirmação e o atraso em relação ao instante planejado.
- **Declare o que está medindo:** cache frio ou quente, configuração padrão ou ajustada. Aqui os dois bancos rodam com a **configuração padrão**, e todo desvio é anunciado.
- **Mesmas condições:** o mesmo hardware, o mesmo dataset (gerado uma vez, com seed fixa), um banco por vez e consultas equivalentes linha a linha nos dois arquivos `.sql`.
- **Desconfie de benchmark de fornecedor:** a escolha da carga, do tuning e da edição decide o vencedor antes da primeira medição.

## 1.8. Seus palpites

Abra [`caderno/previsoes.md`](caderno/previsoes.md) e preencha a coluna **"meu palpite"** de E1 a E10: *quem vence? por quanto? por quê (qual peça da arquitetura)?*

---

# Parte II: prática

## Ambiente

![Topologia na AWS, região us-east-1, VPC padrão, mesma subnet e mesma AZ, dentro de um Security Group que libera o tráfego entre as três instâncias. O aluno acessa pelo navegador o hub, lab-bench-hub, nas portas 8080 do code-server e 3000 do Grafana; o hub também roda o Prometheus, o harness bench em Python e um nginx nulo para o E0. O harness fala por HTTP, pelo IP privado, com lab-bench-clickhouse, onde roda o clickhouse-server nas portas 8123 e 9000, e com lab-bench-influxdb, onde roda o influxdb3 serve na porta 8181. Cada máquina de banco tem um node_exporter na porta 9100, raspado pelo Prometheus do hub. O AWS CloudShell executa o launch-lab.sh, que cria primeiro os bancos e depois o hub. Custo de cerca de 0,38 dólar por hora.](diagramas/02a-topologia.svg)

Este laboratório usa **três instâncias EC2 `r5.large`** (2 vCPU, 16 GB, sem *burst* de CPU), provisionadas pelo **AWS CloudShell**. É o maior tamanho que o AWS Academy (Learner Lab) permite, e os bancos precisam dos 16 GB:

| Instância | O que roda |
|---|---|
| `lab-bench-clickhouse-<data-hora>` | ClickHouse 26.10 (configuração padrão) + `node_exporter` |
| `lab-bench-influxdb-<data-hora>` | InfluxDB 3 Core 3.12 (configuração padrão) + `node_exporter` |
| `lab-bench-hub-<data-hora>` | code-server, o harness `bench`, DuckDB, Prometheus e Grafana |

Você só abre o **hub**. Cada banco tem uma máquina inteira para si, então a CPU e a memória que você vê no Grafana são do banco, sem a concorrência do outro.

> **ATENÇÃO:**
> 1. **Região:** use sempre **Norte da Virgínia (`us-east-1`)**.
> 2. **Custos:** as três instâncias custam cerca de **US$ 0,38/h** juntas (cerca de US$ 1,50 numa aula de 4 h). Ao encerrar, **pare as três** (ou aguarde o desligamento automático da sessão).
> 3. **Não recrie as máquinas para continuar o trabalho:** cada execução do `launch-lab.sh` cria **três instâncias novas e vazias**. Se elas já existirem, siga [Retomando o laboratório](#retomando-o-laboratório).

### Passo 1: Abrir o AWS CloudShell
1. Faça login no Console da AWS pelo painel do AWS Academy.
2. Confirme a região **N. Virginia (`us-east-1`)** no canto superior direito.
3. Clique no ícone do **AWS CloudShell** (`>_`) ao lado da barra de pesquisa e aguarde o terminal carregar.

### Passo 2: Executar o script de provisionamento
```
curl -sS https://raw.githubusercontent.com/labzinho/clickhouse-influxdb-benchmark/main/launch-lab.sh | bash
```

O script:
- Descobre a VPC padrão e uma subnet pública.
- Cria o Security Group `lab-bench-sg`, que libera `8080` (IDE), `3000` (Grafana) e `22` (SSH) para a internet e **todo o tráfego entre as três instâncias**.
- Cria **primeiro** as máquinas do ClickHouse e do InfluxDB, lê os IPs privados delas e então cria o hub, já apontando para os dois bancos.
- Assim que os bancos respondem, o hub carrega no InfluxDB a base `historico`: os mesmos 30 dias de telemetria, os pedidos e os clientes do E9. Esse histórico só vira Parquet cerca de 1 h depois (seção [1.2](#12-o-caminho-da-escrita)); quando você chegar ao E8, ele já estará persistido.
- Exibe o IP público do hub e os links de acesso.

### Passo 3: Acessar a IDE
1. Abra `http://<IP-PUBLICO-DO-HUB>:8080`. Se a página não responder, **aguarde de 3 a 5 minutos** e atualize.
2. Abra um terminal: menu (três linhas) > **Terminal** > **New Terminal**.
3. Abra também o Grafana em `http://<IP-PUBLICO-DO-HUB>:3000` (usuário `admin`, senha `admin`) e deixe o dashboard **Recursos** aberto numa aba: ele mostra a CPU e a memória das duas máquinas de banco lado a lado durante todos os experimentos. O dashboard **Sala de controle** (E7) só mostra dados do InfluxDB depois da primeira escrita na base `bench` (E1 ou `bench produce`).

Verifique se o hub enxerga os dois bancos:
```sh
# A.1
bench ping

```

Output esperado:
```
clickhouse: 26.10.4.207
influxdb: 3.12.3
```

### Retomando o laboratório
Se a sessão do AWS Academy expirar, as instâncias serão paradas. **Não execute o `launch-lab.sh` novamente.**
1. No Console AWS (`us-east-1`), acesse **EC2** > **Instances**.
2. Selecione as **três** instâncias `lab-bench-*-<data e hora>` (as mais recentes) e clique em **Instance state** > **Start instance**.
3. Aguarde o status **Running** e copie o novo **Public IPv4 address** do **hub** (só o IP público muda; os IPs privados, que o hub usa para falar com os bancos, continuam os mesmos).
4. Acesse `http://<NOVO_IP_PUBLICO_DO_HUB>:8080`. Os dados dos dois bancos são preservados.

### Convenções
- Cada bloco de comando tem um rótulo na primeira linha, como `# E2.1` (experimento E2, primeiro bloco). O bloco sem rótulo logo depois mostra a saída esperada.
- As saídas esperadas vêm de uma execução de referência nesta mesma topologia. **Os seus números vão variar**, às vezes bastante; o que deve se repetir é a **ordem de grandeza** e **quem vence**.
- Todo `bench run` imprime uma tabela e grava um CSV em `/home/coder/bench/results/`. Os números aparecem em ms (`_ms`), pontos por segundo (`pontos_s`), porcentagem de CPU da máquina do banco (`cpu_avg_pct`, média durante a medição) e GiB de memória.

---

## 2. O harness e os dados

![Fluxo do harness. bench gen, com seed fixa, gera data/telemetria.parquet com 10,8 milhões de linhas. Esse arquivo é serializado em memória em Line Protocol para o InfluxDB e em ArrowStream para o ClickHouse. bench run eXX envia com N clientes, um banco de cada vez, para o InfluxDB 3 Core pelo endpoint write_lp e para o ClickHouse por INSERT FORMAT, ou para um endpoint nulo no E0. bench produce escreve ao vivo nos dois. Cada experimento grava um CSV em results com p50, p95, p99, CPU e disco. O Prometheus raspa os node_exporter das máquinas de banco, e o Grafana mostra painéis lado a lado a partir do Prometheus, dos CSV e dos dois bancos. Regras: o gerador nunca é o gargalo, o mesmo dataset nos dois, cada banco no formato que a documentação recomenda, um banco por vez, aquecer, repetir e relatar percentis.](diagramas/02b-harness.svg)

O `bench` é um programa em Python que está em [`bench/`](bench/). Ele usa a **mesma biblioteca HTTP** (`httpx`) para os dois bancos e só faz o que o nome do experimento diz. Vale abrir o código de um experimento antes de rodá-lo: ele é curto de propósito.

| Comando | O que faz |
|---|---|
| `bench gen` | gera o dataset de telemetria (seed fixa) em Parquet |
| `bench run eXX` | roda um experimento, imprime a tabela e grava `results/eXX-*.csv` |
| `bench produce --rate N` | produtor contínuo, o mesmo fluxo nos dois bancos (E7) |
| `bench sql clickhouse\|influxdb "SELECT ..."` | roda uma consulta e imprime o resultado |
| `bench reset clickhouse\|influxdb` | devolve um banco ao estado inicial (a base `historico` é mantida) |
| `bench restart influxdb [flags]` | reinicia o InfluxDB com flags do `influxdb3 serve` (E8) |

### 2.a. O dataset de telemetria
500 sensores (`device_id`) espalhados em 10 `site` e 5 `modelo`, um ponto a cada 2 min por sensor, durante 30 dias: **10,8 milhões de linhas**, com sazonalidade diária e ruído. Os sensores não são sincronizados: cada um tem a sua fase dentro dos 2 min, com um pouco de *jitter*, como na vida real.

```sh
# 2.a.1
bench gen

```

Output esperado:
```
10 800 000 linhas → /home/coder/bench/data/telemetria.parquet
```

```sh
# 2.a.2
duckdb -c "SELECT * FROM 'data/telemetria.parquet' LIMIT 5;
           SELECT count(*) AS linhas, count(DISTINCT device_id) AS devices, min(time), max(time) FROM 'data/telemetria.parquet';"

```

Output esperado (as datas são as do dia em que você roda):
```
┌────────────────────────────┬─────────┬─────────┬───────────┬─────────────┬─────────┬──────────┬─────────┐
│            time            │  site   │ modelo  │ device_id │ temperatura │ umidade │ vibracao │ bateria │
│       timestamptz_ns       │ varchar │ varchar │  varchar  │   double    │ double  │  double  │ double  │
├────────────────────────────┼─────────┼─────────┼───────────┼─────────────┼─────────┼──────────┼─────────┤
│ 2026-10-30 12:56:00.793+00 │ site-01 │ A100    │ dev-00051 │       30.44 │    44.3 │    1.252 │    57.6 │
│ 2026-10-30 12:56:00.969+00 │ site-02 │ C300    │ dev-00422 │       27.73 │    43.6 │    1.419 │    50.3 │
│ 2026-10-30 12:56:01.084+00 │ site-04 │ E500    │ dev-00394 │       29.58 │    45.8 │    0.982 │    34.9 │
│ 2026-10-30 12:56:01.576+00 │ site-04 │ A100    │ dev-00204 │       28.21 │    44.3 │    1.014 │    59.2 │
│ 2026-10-30 12:56:01.935+00 │ site-08 │ D400    │ dev-00238 │       28.71 │    45.2 │    1.793 │    61.8 │
└────────────────────────────┴─────────┴─────────┴───────────┴─────────────┴─────────┴──────────┴─────────┘
┌──────────┬─────────┬────────────────────────────┬────────────────────────────┐
│  linhas  │ devices │        min("time")         │        max("time")         │
│  int64   │  int64  │       timestamptz_ns       │       timestamptz_ns       │
├──────────┼─────────┼────────────────────────────┼────────────────────────────┤
│ 10800000 │     500 │ 2026-10-30 12:56:00.793+00 │ 2026-11-29 12:55:59.707+00 │
└──────────┴─────────┴────────────────────────────┴────────────────────────────┘
```

### 2.b. As três tabelas do ClickHouse
No InfluxDB não há o que criar: a tabela `telemetria` nasce da primeira escrita. No ClickHouse, o E1 cria **três** versões da mesma tabela:

```sql
-- sql/clickhouse/telemetria_ingenua.sql: "do jeito óbvio"
CREATE TABLE telemetria_ingenua (
  time DateTime64(9), site String, modelo String, device_id String,
  temperatura Float64, umidade Float64, vibracao Float64, bateria Float64
) ENGINE = MergeTree ORDER BY time;

-- sql/clickhouse/telemetria_gorilla.sql: a "receita" de muitos guias de séries temporais
--   igual à ajustada, mas com CODEC(Gorilla, ZSTD) nos floats

-- sql/clickhouse/telemetria.sql: ajustada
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

> **Entendendo a tabela ajustada:**
> - `ORDER BY (site, device_id, time)`: grava juntos os pontos da mesma série, em ordem de tempo. Valores vizinhos ficam parecidos, e a compressão agradece.
> - `CODEC(Delta, ZSTD)` no tempo: guarda a diferença entre timestamps vizinhos (quase constante dentro de uma série) e comprime.
> - `LowCardinality` em `site` e `modelo` (10 e 5 valores): dicionário. Em `device_id`, não (seção [1.5](#15-cardinalidade)).
> - `PARTITION BY toDate(time)`: uma partição por dia, que permite podar dias inteiros e apagar um dia com `DROP PARTITION`.

---

## E0. Calibração: o gerador não é o gargalo

**Pergunta.** Quantos pontos por segundo o hub consegue *enviar*, se o banco respondesse instantaneamente?

**Seu palpite.** Anote no caderno.

```sh
# E0.1
bench run e00 --clients 16

```

Output esperado:
```
  banco  variação       pontos_s   MiB_s   MiB     segundos  erros
  -----  -------------  ---------  ------  ------  --------  -----
  nulo   line-protocol  7 130 937  913.79   1 384     1.515      0
  nulo   arrowstream    8 852 536  608.79  742.72     1.220      0
```

**O que observar.** O hub envia de 7 a 9 milhões de pontos/s para um endpoint que responde sem fazer nada (um nginx no próprio hub). Guarde esse número: nenhum banco vai chegar perto dele no E1, então o que o E1 mede é o banco, e não o Python.

**Por quê.** Os payloads são serializados **antes** da medição e ficam na memória; durante a medição, o cliente só faz POST. Repare também que o mesmo dado ocupa quase o dobro em Line Protocol (texto) do que em ArrowStream (binário colunar).

---

## E1. Carga histórica em lote + disco

**Pergunta.** Quanto tempo leva para carregar as 10,8 milhões de linhas em cada banco, e quanto elas ocupam em disco? Qual das três tabelas do ClickHouse fica menor?

**Seu palpite.** Anote no caderno, **incluindo a ordem das três tabelas do ClickHouse por tamanho**.

```sh
# E1.1
bench run e01 --clients 16

```

Output esperado (velocidade):
```
  banco       variação            pontos_s  segundos  lote_p50_ms  lote_p99_ms  erros  cpu_avg_pct  mem_max_gib
  ----------  ------------------  --------  --------  -----------  -----------  -----  -----------  -----------
  clickhouse  telemetria_ingenua   927 528     11.64       140.92       333.85      0        95.42        1.213
  clickhouse  telemetria_gorilla   765 601     14.11       177.86       474.87      0        70.84        1.190
  clickhouse  telemetria           872 025     12.38       169.57       349.87      0        64.22        1.109
  influxdb    telemetria           158 741     68.04        1 000        1 061      0        66.01        4.668
```

Output esperado (disco):
```
  banco       variação            linhas    parts  parquet_arquivos  MiB_disco  bytes_por_ponto  taxa_compressao
  ----------  ------------------  --------  -----  ----------------  ---------  ---------------  ---------------
  clickhouse  telemetria_ingenua  10800000      8                       186.50            18.11            4.643
  clickhouse  telemetria_gorilla  10800000    109                       193.25            18.76            3.171
  clickhouse  telemetria          10800000    112                       110.76            10.75            5.568
  influxdb    telemetria          10800000                        0          0                —
```

**O que observar.**
1. **Bytes por ponto.** A tabela ajustada ocupa **40 % menos** que a ingênua (10,8 × 18,1 bytes/ponto). E a `telemetria_gorilla`, a "boa prática" de séries temporais, ficou **maior que a ingênua**.
2. **`lote_p50_ms` do InfluxDB: ~1.000 ms.** Cada lote espera o flush do WAL. A vazão do InfluxDB, então, é praticamente *clientes × tamanho do lote ÷ 1 s*: com 4 clientes seriam ~40 mil pontos/s, com 16, ~160 mil. A vazão é a mesma em máquinas maiores (numa de 4 vCPU, a CPU ficou em 34 %; aqui, em ~66 %): o que limita é a **espera** pelo flush, não o processador.
3. **`parquet_arquivos = 0`.** Logo depois da carga, o InfluxDB ainda não gravou **nenhum** Parquet: os 10,8 milhões de pontos estão no buffer em memória (veja `mem_max_gib`) e no WAL.

Agora compare com a base `historico`, com os mesmos 30 dias, carregada no boot da máquina há mais de 1 h:
```sh
# E1.2
bench sql influxdb --database historico \
  "SELECT count(*) AS arquivos, sum(row_count) AS linhas, sum(size_bytes) / 1048576.0 AS mib,
          sum(size_bytes) / sum(row_count) AS bytes_por_ponto
   FROM system.parquet_files WHERE table_name = 'telemetria'"

```

Output esperado:
```
  arquivos  linhas    mib     bytes_por_ponto
  --------  --------  ------  ---------------
      4321  10800000  195.73               19
  (1 linhas)
```

São **~4.320 arquivos** (30 dias × 144 janelas de 10 min; um a mais quando os 30 dias começam no meio de uma janela) e **19 bytes/ponto**, contra 10,8 no ClickHouse ajustado. Se aparecer `0`, a base ainda não foi persistida: o snapshot acontece ~1 h depois da carga do boot (ou antes, se houver bastante escrita no meio). Volte a esta consulta mais tarde.

**Por quê.**
- Compressão colunar depende de **ordem**. Com `ORDER BY time`, pontos de 500 sensores se intercalam; com `ORDER BY (site, device_id, time)`, os valores vizinhos são da mesma série e mudam pouco. O `device_id`, por exemplo, cai de 1,5 para 0,01 byte por ponto.
- O **Gorilla** foi feito para floats que mudam devagar (ele grava o XOR com o valor anterior). Leituras de sensor **com ruído e arredondadas** (22,37; 22,41; 22,35...) produzem XORs cheios de bits, e ele piora o que o ZSTD faria sozinho. Na coluna `vibracao`, passa de 2,6 para 7,8 bytes por ponto. **Boa prática sem medir é palpite.**
- Sem configurar nada, o InfluxDB fica no patamar do ClickHouse **ingênuo** (19,0 bytes/ponto). O ClickHouse só passa à frente quando alguém modela, e esse é exatamente o eixo "quem modela" da seção [1.4](#14-quem-modela).
- O `async_insert` (padrão) também agrupou os lotes do ClickHouse; por isso o tempo por lote fica entre 140 e 180 ms.

---

## E2. Escrita pequena e frequente

**Pergunta.** E se 200 sensores mandarem **um ponto por requisição**, cada um uma vez por segundo, como na vida real? Quanto demora a confirmação em cada banco, e quanto isso custa de CPU?

**Seu palpite.** Anote no caderno a latência de confirmação esperada para cada variação.

O experimento roda cinco variações, 60 s cada (mais 10 s de aquecimento, que não entram na conta):

| Variação | Banco | O que muda |
|---|---|---|
| `sync` | ClickHouse | `async_insert=0`: cada INSERT vira uma part |
| `async_wait` | ClickHouse | **padrão**: o servidor agrupa e confirma depois de gravar |
| `async_nowait` | ClickHouse | o servidor agrupa e confirma **antes** de gravar |
| `padrao` | InfluxDB | confirma depois do flush do WAL |
| `no_sync` | InfluxDB | confirma **antes** do flush do WAL |

```sh
# E2.1
bench run e02 --sensors 200 --duration 60

```

Output esperado:
```
  clickhouse sync: 200 sensores × 60s...
  clickhouse async_wait: 200 sensores × 60s...
  clickhouse async_nowait: 200 sensores × 60s...
  influxdb padrao: 200 sensores × 60s...
  influxdb no_sync: 200 sensores × 60s...
  banco       variação      ok_s    erros  ack_p50_ms  ack_p99_ms  atraso_p50_ms  atraso_p99_ms  parts_particao_pico  cpu_avg_pct
  ----------  ------------  ------  -----  ----------  ----------  -------------  -------------  -------------------  -----------
  clickhouse  sync          199.89      0       9.957      260.40          10.04         260.46                   38        89.13
  clickhouse  async_wait    199.28      0      121.60      219.52         121.66         221.28                    7        21.33
  clickhouse  async_nowait  200.01      0       1.560       3.666          1.625          3.764                    7        20.62
  influxdb    padrao        198.59      0      555.01       1 040         555.66          1 053                             1.862
  influxdb    no_sync       200.01      0       0.884       15.13          0.948          17.76                             1.653
```

As duas latências:
- **`ack`** (confirmação): do envio até a resposta. É o que o banco "custa" para cada requisição.
- **`atraso`**: do instante em que o sensor *deveria* ter enviado até a resposta. Inclui a fila que se forma quando o sensor não consegue manter o ritmo.

**O que observar.**
1. **ClickHouse síncrono:** a confirmação mais rápida com durabilidade (~10 ms), mas a CPU do servidor vai a **~90 %** só para criar e fundir parts, contra ~20 % no padrão, e a partição chega a 38 parts. Cada INSERT gera uma part. Abra o dashboard **Recursos** e veja a diferença.
2. **ClickHouse padrão (`async_wait`):** ~120 ms de confirmação, o tempo do buffer do servidor juntar as escritas.
3. **InfluxDB padrão:** confirmação de **~0,5 s no p50 e ~1 s no p99**, com o servidor praticamente ocioso (2 % de CPU). Cada escrita espera o próximo flush do WAL, que acontece a cada 1 s: como os sensores não estão sincronizados, a espera média é meio segundo. Num ensaio anterior, com os sensores todos disparando no mesmo instante, a confirmação foi de ~1 s e o `atraso` passou de 1,5 s: o sensor que atrasa manda o próximo ponto logo depois de um flush e espera o seguinte inteiro (*coordinated omission*). Quando `atraso` ≈ `ack`, como aqui, o gerador acompanhou o ritmo.
4. **`async_nowait` × `no_sync`:** os dois confirmam em ~1 ms. É a mesma troca nos dois bancos: **latência × durabilidade**. Se o servidor cair, o que estava no buffer se perde.

**Por quê.** Os dois agrupam escritas (diagrama da seção [1.2](#12-o-caminho-da-escrita)). A diferença está em onde agrupam, por quanto tempo esperam e quem decide: no ClickHouse, a configuração da consulta; no InfluxDB, o intervalo do WAL.

> O INSERT síncrono a 200 escritas/s **não derruba** o ClickHouse: com a CPU perto do limite, os merges ainda acompanham, e o limite que bloqueia escritas (`parts_to_throw_insert`) é de 3.000 parts por partição. Para vê-lo protestar ("too many parts"), seria preciso muito mais carga; veja o extra X4.

---

## E3. Frescor: escrevi, quando consigo ler?

**Pergunta.** Depois que a escrita foi confirmada, em quanto tempo o ponto aparece numa consulta? E no InfluxDB, que grava em Parquet, isso demora?

**Seu palpite.** Anote no caderno, para cada variação do E2.

```sh
# E3.1
bench run e03

```

Output esperado:
```
  clickhouse sync: 30 marcas...
  clickhouse async_wait: 30 marcas...
  clickhouse async_nowait: 30 marcas...
  influxdb padrao: 30 marcas...
  influxdb no_sync: 30 marcas...
  banco       variação      ack_p50_ms  visivel_p50_ms  visivel_p99_ms  na_1a_consulta_pct  nunca_visivel
  ----------  ------------  ----------  --------------  --------------  ------------------  -------------
  clickhouse  sync               5.360           5.512           13.05                 100              0
  clickhouse  async_wait         5.590           5.987           11.82                 100              0
  clickhouse  async_nowait       2.315           12.96           20.52               6.667              0
  influxdb    padrao            794.84           4.775           18.80                 100              0
  influxdb    no_sync            1.257          798.62          898.44                   0              0
```

O harness grava 30 pontos-marcadores por variação (numa tabela à parte, `frescor`) e consulta em laço até ver cada um. Colunas: `ack` é a confirmação da escrita; `visivel` é o tempo entre a confirmação e a primeira consulta que enxerga o ponto; `na_1a_consulta_pct` é a porcentagem de marcas vistas já na primeira consulta.

**O que observar.**
1. **InfluxDB padrão:** a escrita demora ~800 ms para ser confirmada (o flush do WAL), mas, uma vez confirmada, o ponto aparece **na primeira consulta**, sem ter virado Parquet: ele é lido do buffer em memória. É aqui que a premissa "Parquet = lento" cai.
2. **InfluxDB com `no_sync`:** a confirmação cai para ~1 ms, mas o ponto só aparece **~800 ms depois**, quando o WAL é gravado. A latência não sumiu: mudou de lugar.
3. **ClickHouse:** síncrono e `async_wait` aparecem na primeira consulta; `async_nowait` confirma em ~2 ms e só aparece depois do flush do buffer do servidor. É a mesma troca do `no_sync`.

**Por quê.** Diagrama da seção [1.2](#12-o-caminho-da-escrita): o dado quente do InfluxDB mora no buffer Arrow em memória, e o Parquet é a camada fria.

---

## E4. Schema-on-write: o firmware mudou

**Pergunta.** O firmware novo dos sensores passou a mandar `pressao` (field novo) e `firmware` (tag nova). E um device com defeito manda `temperatura="erro"`. O que acontece em cada banco?

**Seu palpite.** Anote no caderno.

```sh
# E4.1
bench run e04

```

Output esperado:
```
  banco       variação                                        resultado                linhas_enviadas  detalhe
  ----------  ----------------------------------------------  -----------------------  ---------------  -----------------------------------------------------------------------------------
  influxdb    1. lote normal                                  aceito                                 2
  influxdb    2. firmware novo (tag firmware, field pressao)  aceito                                 2
  influxdb    3. um device manda temperatura="erro"           parcial                                3  linha 2: invalid column type for column 'temperatura', expected float, got string
  influxdb    4. erro de digitação (temperatrua)              aceito                                 1
  influxdb    → resultado final                               7 linhas, 2 com pressao                8  colunas: device_id, firmware, modelo, pressao, site, temperatrua, temperatura, time
  clickhouse  1. lote normal                                  aceito                                 2  gravadas: 2
  clickhouse  2. firmware novo (tag firmware, field pressao)  aceito                                 2  gravadas: 2
  clickhouse  3. um device manda temperatura="erro"           recusado                               3  Cannot read floating point value here: erro"}
  clickhouse  4. erro de digitação (temperatrua)              aceito                                 1  gravadas: 1; temperatura gravada = 0 (valor padrão do tipo)
  clickhouse  2b. o mesmo lote com skip_unknown_fields=0      recusado                               2  Unknown field found while parsing JSONEachRow format: firmware:
  clickhouse  → resultado final                               5 linhas, 0 com pressao                8  colunas: bateria, device_id, modelo, site, temperatura, time, umidade, vibracao
  clickhouse  5. depois do ALTER TABLE ADD COLUMN             aceito                                 2  linhas com pressao: 2
```

**O que observar.**
- O InfluxDB cria as colunas `firmware` e `pressao` sozinho e rejeita **só** a linha com tipo errado, com uma mensagem clara.
- O ClickHouse, **na configuração padrão**, aceita o lote e **descarta `firmware` e `pressao` em silêncio** (`input_format_skip_unknown_fields=1`). A linha com `temperatura="erro"` derruba o lote inteiro.
- O erro de digitação (`temperatrua=22.6`): o InfluxDB cria uma coluna nova, `temperatrua`; o ClickHouse descarta o campo e grava a linha com **`temperatura = 0`**, o valor padrão do tipo. Nos dois casos, ninguém é avisado.

**Por quê.** Seção [1.4](#14-quem-modela): flexibilidade × contrato. O descarte silencioso é o pior dos mundos: nada dá erro, e o dado simplesmente não está lá. A correção é um `ALTER TABLE ... ADD COLUMN` (ou modelar com o tipo `JSON`).

---

## E5. Cardinalidade em degraus

**Pergunta.** O mesmo volume de pontos (1 h de dados), com 1 mil e depois com 100 mil `device_id` distintos. Como cada banco se comporta na ingestão, na memória, no disco e num `GROUP BY device_id`?

**Seu palpite.** Anote no caderno.

```sh
# E5.1
bench run e05 --series 1000,100000

```

Output esperado:
```
  banco       variação                                 pontos_s  bytes_por_ponto  ram_delta_gib  group_by_p50_ms  grupos  lvc_series  lvc_p50_ms  lvc_ram_delta_gib  erro
  ----------  ---------------------------------------  --------  ---------------  -------------  ---------------  ------  ----------  ----------  -----------------  ----
  clickhouse  1000 séries, device_id String             671 100            9.547          0.079           101.70    1000
  clickhouse  1000 séries, device_id LowCardinality     636 874            9.479         -0.104            91.42    1000
  influxdb    1000 séries                               155 410                           0.343            1 408    1000        1000       43.08              0.051
  clickhouse  100000 séries, device_id String           617 583            11.56          0.068           409.06  100000
  clickhouse  100000 séries, device_id LowCardinality   489 063            11.53         -0.030           413.95  100000
  influxdb    100000 séries                             151 948                           0.360            2 181  100000      100000       4 592              1.236
```

**O que observar.**
1. **Ingestão:** o ClickHouse carrega de 500 a 670 mil pontos/s nos dois degraus; o InfluxDB, ~150 mil. Para os dois, 100 mil séries ainda não é problema na escrita.
2. **`GROUP BY device_id`:** fica 4× mais lento no ClickHouse (~100 → ~410 ms) e 1,5× no InfluxDB (1,4 → 2,2 s). Com 100 mil grupos, quem pesa é o número de grupos, não o banco.
3. **`LowCardinality` não ajudou:** o disco e a consulta ficaram iguais, e a ingestão, com 100 mil valores, caiu ~20 %. Ele vale para colunas com poucos valores distintos (como `site` e `modelo`), não para um identificador com 100 mil valores.
4. **O Last Value Cache sofre com a cardinalidade:** com mil séries responde em 42 ms; com 100 mil, leva **4,6 s** e a memória do InfluxDB sobe **~1,2 GiB** só para responder. O cache guarda uma entrada por série, e devolver 100 mil delas já não é "consultar o último valor". O degrau de 1 milhão de séries fica no extra X1 (e derruba o servidor).

**Por quê.** Seção [1.5](#15-cardinalidade).

---

## E6. Último valor de cada série

**Pergunta.** Qual é a leitura mais recente de cada um dos 500 sensores? É a pergunta da "sala de controle".

**Seu palpite.** Anote no caderno.

Quatro variações:
- **InfluxDB sem cache:** `SELECT ... ORDER BY time DESC` por série;
- **InfluxDB com Last Value Cache:** `influxdb3 create last_cache` e consulta com `last_cache('telemetria')`;
- **ClickHouse:** `argMax(temperatura, time) GROUP BY device_id`;
- **ClickHouse com materialized view** `ReplacingMergeTree` mantendo o estado atual.

O cache e a materialized view só enxergam escritas **novas**. Por isso o experimento cria os dois e, em seguida, carrega a "última hora" de um sistema ao vivo: os 500 sensores reportando a cada segundo (1,8 milhão de pontos em cada banco).

```sh
# E6.1
bench run e06

```

Output esperado:
```
  influxdb sem_cache...
  influxdb last_value_cache...
  clickhouse argmax...
  clickhouse mv_estado_atual...
  banco       variação          sensores  p50_ms  p95_ms  p99_ms  erro
  ----------  ----------------  --------  ------  ------  ------  ----
  influxdb    sem_cache              500   1 937   2 039   2 040
  influxdb    last_value_cache       500   31.08   32.53   32.83
  clickhouse  argmax                 500  116.16  131.52  138.77
  clickhouse  mv_estado_atual        500   12.57   16.44   18.15
```

**O que observar.** A latência p50/p99 das quatro variações. O InfluxDB sem cache é o mais lento de todos (~2 s), e o Last Value Cache derruba a mesma resposta para ~30 ms. O `argMax` do ClickHouse responde em ~115 ms sem nenhum preparo, e a materialized view é a mais rápida (~13 ms). O Last Value Cache é um recurso pronto para essa pergunta; no ClickHouse, a resposta rápida existe, mas é **modelada** (alguém precisa criar e manter a materialized view).

**Por quê.** Seções [1.3](#13-o-caminho-da-leitura) e [1.4](#14-quem-modela). É o terreno natural de um banco de séries temporais.

---

## E7. Dashboard recente com usuários simultâneos

**Pergunta.** Um dashboard com 4 painéis: média por site a cada 10 s nos últimos 15 min, vibração máxima por modelo na última hora, pontos por minuto e os 10 sensores mais quentes. Como os dois bancos respondem a 10 e depois a 50 usuários atualizando o dashboard ao mesmo tempo, **com dados chegando**?

**Seu palpite.** Anote no caderno.

Deixe o produtor rodando em outro terminal:
```sh
# E7.1
bench produce --rate 500

```

```sh
# E7.2
bench run e07 --users 10,50

```

Output esperado:
```
  clickhouse: 10 usuários × 60s (4 painéis a cada 5 s)...
  influxdb: 10 usuários × 60s (4 painéis a cada 5 s)...
  clickhouse: 50 usuários × 60s (4 painéis a cada 5 s)...
  influxdb: 50 usuários × 60s (4 painéis a cada 5 s)...
  banco       variação     consultas_s  p50_ms  p95_ms  p99_ms  erros  cpu_avg_pct  cpu_max_pct
  ----------  -----------  -----------  ------  ------  ------  -----  -----------  -----------
  clickhouse  10 usuários        8.027   73.26   94.07  105.34      0        54.95        67.79
  influxdb    10 usuários        1.227   7 558  16 071  19 412      0        99.74          100
  clickhouse  50 usuários        11.22   4 429   6 276   6 603      0        99.63          100
  influxdb    50 usuários        4.602  10 019  18 895  23 249      0        99.86          100
```

**O que observar.** p95/p99 e consultas por segundo nos dois níveis de concorrência, e a CPU dos servidores no Grafana. A demanda é de 8 consultas/s com 10 usuários (10 × 4 painéis a cada 5 s) e de 40 com 50. Se a vazão ficar abaixo da demanda, o banco saturou: as consultas esperam na fila, e o p99 dispara.
1. **10 usuários:** o ClickHouse atende as 8 consultas/s com p50 de ~75 ms e 55 % de CPU. O InfluxDB já está saturado: atende ~1,2 consulta/s, com p50 de 7,5 s e a CPU em 100 %.
2. **50 usuários:** o ClickHouse também satura (11 de 40 consultas/s, p50 de 4,4 s, CPU em 100 %). O InfluxDB atende ~4,6 consultas/s, e o p99 passa de 20 s.
3. Numa máquina de 2 vCPUs, a pergunta "quantos usuários aguenta?" tem resposta diferente para cada banco: é isso que um benchmark de concorrência mede. O mesmo dashboard está montado no Grafana para os dois bancos (`date_bin` no InfluxDB, `toStartOfInterval` no ClickHouse): compare os painéis lado a lado.

**Por quê.** Dado recente: buffer em memória (InfluxDB) × parts recentes ainda não fundidas (ClickHouse).

---

## E8. Histórico longo

**Pergunta.** Média diária de temperatura por site nos **30 dias**. Quanto tempo leva em cada banco?

**Seu palpite.** Anote no caderno.

As consultas, equivalentes linha a linha, estão em [`sql/clickhouse/e08.sql`](sql/clickhouse/e08.sql) e [`sql/influxdb/e08.sql`](sql/influxdb/e08.sql).

```sh
# E8.1
bench run e08

```

Output esperado:
```
  banco       variação            linhas_resultado  p50_ms  p95_ms  p99_ms  parts  parquet_arquivos  cpu_avg_pct  erro
  ----------  ------------------  ----------------  ------  ------  ------  -----  ----------------  -----------  ----
  clickhouse  telemetria_ingenua               310  896.23  928.27  937.10      8                          98.28
  clickhouse  telemetria                       310  980.09   1 069   1 070    116                          98.51
  influxdb    historico                                                                        4321               External error: Query would scan 432 Parquet files, exceeding the file limit. ...
```

O InfluxDB **recusou** a consulta. Reinicie o servidor com o limite aumentado e repita:
```sh
# E8.2
bench restart influxdb --query-file-limit 5000
bench run e08 --targets influxdb --label limite5000

```

Output esperado:
```
  banco     variação    linhas_resultado  p50_ms  p95_ms  p99_ms  parts  parquet_arquivos  cpu_avg_pct  erro
  --------  ----------  ----------------  ------  ------  ------  -----  ----------------  -----------  ----
  influxdb  limite5000               310   2 544   2 562   2 568                     4321        93.64
```

E se o histórico ainda estivesse **só na memória**? Para ver isso, é preciso impedir o snapshot: qualquer escrita contínua (como as dos experimentos anteriores) acumula arquivos de WAL e dispara um snapshot, que persiste em Parquet **tudo** o que está no buffer, inclusive a base `bench` do E1. Reinicie o InfluxDB com o snapshot suspenso e deixe o E8 recarregar os 30 dias numa base nova, `memoria`. Atenção: a carga leva ~80 s e cada execução da consulta, **cerca de 3 minutos**.
```sh
# E8.3
bench restart influxdb --query-file-limit 5000 --wal-files-per-snapshot 100000 --force-snapshot-max-age 24h
bench run e08 --targets influxdb --database memoria --carregar --label memoria --reps 3 --warmup 0

```

Output esperado:
```
  base memoria: 10 800 000 pontos em 79 s (0 erros)
  influxdb memoria: 0 aquecimento + 3 repetições...
  banco     variação  linhas_resultado  p50_ms   p95_ms   p99_ms   parts  parquet_arquivos  cpu_avg_pct  erro
  --------  --------  ----------------  -------  -------  -------  -----  ----------------  -----------  ----
  influxdb  memoria                310  182 116  183 071  183 156                        0        52.88
```

Ao terminar, devolva o snapshot ao padrão (mantendo o limite de arquivos para o E9) e apague a base `memoria`:
```sh
# E8.4
bench restart influxdb --query-file-limit 5000
bench reset influxdb

```

**O que observar.**
1. **ClickHouse: ~0,9 a 1 s nas duas tabelas** (e também na `telemetria_gorilla`, se você incluí-la com `--targets`). Aqui a modelagem quase não muda a latência; o ganho dela foi em disco (E1). A CPU fica em ~98 %: o ClickHouse usa as 2 vCPUs.
2. **InfluxDB com o limite padrão: recusa.** São ~4.320 arquivos Parquet (um por janela de 10 min), e o Core não abre mais de 432 numa consulta. No ClickHouse, o mesmo histórico está em 8 a 116 parts.
3. **InfluxDB com o limite aumentado: 2,5 s**, cerca de 2,6× o ClickHouse. O log do servidor diz por quê: `cannot use pre-sorted parquet files, fan-out too wide n_files=4310 max_parquet_fanout=1000`. Arquivos demais para aproveitar a ordenação: falta compactação.
4. **InfluxDB com tudo na memória: ~3 min.** O mesmo dado, em Parquet, levou 2,5 s. A deduplicação sobre ~4.320 pedaços do buffer não se divide entre os núcleos (`cannot split dedup operation, fanout too wide`) e roda em ~1 vCPU (53 % da máquina de 2 vCPUs). **A premissa "Parquet é lento" cai de novo, ao contrário:** para histórico longo, o buffer em memória é que é o caminho lento.

**Por quê.** Seções [1.3](#13-o-caminho-da-leitura) e [1.6](#16-além-do-motor). No Core, isso é um limite **da edição**: as saídas reais são o compactor do Enterprise ou guardar o histórico em outro lugar (por exemplo, *downsampling* com um plugin da Processing Engine, ou o Parquet lido por outra engine). Pergunta para discussão: *o InfluxDB 3 Core é um banco de dados recentes?*

---

## E9. SQL analítico com JOIN

**Pergunta.** Receita por UF e por semana, os 10 clientes que mais compraram e o percentil 95 do ticket, juntando `pedidos` (5 milhões de linhas) com `clientes` (14.038 clientes, o mesmo `clientes.csv.gz` do lab colunar).

**Seu palpite.** Anote no caderno.

```sh
# E9.1
bench run e09

```

Output esperado:
```
  banco       variação                   linhas  p50_ms  p95_ms  p99_ms  cpu_avg_pct  erro
  ----------  -------------------------  ------  ------  ------  ------  -----------  ----
  clickhouse  receita_uf_semana             135  548.00  653.96  714.86        97.66
  clickhouse  receita_uf_semana_dictget     135  398.54  422.19  429.41        96.51
  clickhouse  top10_clientes                 10  576.34  594.24  594.34        98.01
  clickhouse  p95_ticket                      1   89.88   98.95  103.32        88.46
  influxdb    receita_uf_semana             135   3 228   3 246   3 248        94.01
  influxdb    top10_clientes                 10   3 266   3 286   3 292        93.64
  influxdb    p95_ticket                      1   1 322   1 346   1 352        91.97
```

Os pedidos e os clientes foram carregados na base `historico` do InfluxDB no boot (já persistidos em Parquet), e o E9 carrega exatamente os mesmos pedidos no ClickHouse. Como os pedidos de 30 dias também ocupam milhares de arquivos, rode o E9 **depois** do `bench restart` do E8.

**O que observar.**
1. **ClickHouse: 90 a 580 ms**; com o dicionário (`dictGet`) no lugar do `JOIN`, a receita por UF cai de ~550 para ~400 ms.
2. **InfluxDB: 1,3 a 3,3 s**, de 6× a 15× mais lento, com os pedidos já em Parquet e o limite de arquivos aumentado no E8.
3. As respostas são idênticas (135, 10 e 1 linha): os dois *conseguem*.

No ClickHouse, o `JOIN` e a mesma consulta com dicionário (`dictGet`). No InfluxDB, `clientes` precisa ser gravada **como série temporal** (cada cliente vira um ponto com timestamp) para existir numa tabela, e o JOIN roda no DataFusion. O InfluxDB 3 *consegue* (SQL completo, window functions), mas modelar uma dimensão como série é desajeitado, e o desempenho mostra quem foi feito para isso.

**Por quê.** "Generalista" de fato: o ClickHouse é um banco analítico com séries temporais dentro; o InfluxDB, um banco de séries temporais com SQL por cima.

---

## E10. Retenção e deleção (demonstração)

**Pergunta.** A LGPD pede para apagar os dados de um sensor; o custo pede para manter só os dias recentes. Como cada banco faz isso?

```sh
# E10.1
bench run e10

```

Output esperado:
```
  banco       variação                                          resultado      detalhe
  ----------  ------------------------------------------------  -------------  --------------------------------------------------------------------------------
  influxdb    1. cria a base com retenção de 1 h                HTTP 200
  influxdb    2. grava 500 pontos de agora e 500 de 2 h atrás   500 visíveis   a escrita dos pontos antigos foi aceita, mas eles não aparecem
  influxdb    3. aumenta a retenção para 3 h                    1000 visíveis  HTTP 200; os pontos de 2 h atrás REAPARECERAM: a retenção é aplicada na consulta
  influxdb    4. DELETE FROM ... WHERE device_id = 'dev-00007'  recusado       Error during planning: DML not supported: Delete
  influxdb    5. apaga a tabela inteira                         HTTP 200       1 ms; é a menor unidade que dá para apagar
  clickhouse  1. DELETE FROM ... WHERE device_id = 'dev-00007'  ok             1080000 → 1077840 linhas em 111 ms. lightweight delete: marca as linhas
  clickhouse  2. ALTER TABLE ... DROP PARTITION '2026-11-26'    ok             1077840 → 925645 linhas em 11 ms. apaga o dia inteiro (arquivos)
  clickhouse  3. MODIFY TTL: guardar só 1 dia                   ok             925645 → 358999 linhas em 250 ms. a regra vale daqui em diante
```

**O que observar.**
- **InfluxDB 3 Core:** a retenção é definida **por base** e pode ser alterada depois (`influxdb3 update database --retention-period`). Ela é aplicada **na consulta**: pontos mais antigos que a retenção são aceitos na escrita mas não aparecem, e, se a retenção aumentar, **eles reaparecem**. Não há DELETE de linhas (`DML not supported: Delete`): a menor unidade que dá para apagar é a tabela.
- **ClickHouse:** `DELETE FROM` (*lightweight delete*, em ~100 ms), `DROP PARTITION` (apaga um dia inteiro instantaneamente, graças ao `PARTITION BY toDate(time)`) e `ALTER TABLE ... MODIFY TTL` a qualquer momento, que remove o que já passou do prazo.

**Por quê.** O ciclo de vida do dado é requisito de primeira classe, e as duas ferramentas oferecem coisas muito diferentes.

---

## Para ir além

Os extras usam o mesmo harness e podem ser feitos em casa.

| # | Extra | O que mostra |
|---|---|---|
| X1 | `bench run x1`: o E5 com 1 milhão de séries | onde cada um sofre: com 1 milhão de grupos, o `GROUP BY` leva ~2,5 s no ClickHouse e ~3,8 s no InfluxDB, e o `LowCardinality` passa a atrapalhar a ingestão (-19 %). Atenção: no teste, **consultar o Last Value Cache com 1 milhão de séries derrubou o InfluxDB** por falta de memória (de 2 para 12,5 GB em 6 s); por isso essa consulta só roda com `--arriscar-lvc`, e de preferência fora da aula |
| X2 | `bench run x2`: formato aberto | os arquivos Parquet de um dia da base `historico`, copiados da máquina do InfluxDB e lidos pelo **DuckDB** sem o banco no meio, contra a mesma pergunta feita ao InfluxDB; e o mesmo dia exportado do ClickHouse em Parquet. Os arquivos ficam em `data/lago/` para você explorar. Discussão: lock-in, data lake, object store |
| X3 | `bench run x3`: E6 a E8 com `pedidos` | último pedido por produto, receita da última hora e receita diária em 30 dias: os mesmos tipos de pergunta, agora sobre eventos de negócio |
| X4 | `bench run x4`: tamanho do lote | pontos/s com lotes de 1 a 100 mil pontos, no ClickHouse (com e sem `async_insert`) e no InfluxDB; o "joelho" da curva, as parts que se acumulam e o limite de 10 MB por requisição do InfluxDB, que recusa os lotes de 100 mil pontos |
| X5 | `bench run x5`: cache frio × quente | o E8 com os caches esvaziados antes de cada execução (o do banco e, nas EC2, o do sistema operacional) contra as mesmas consultas repetidas: quanto da latência é disco |

### Como o ambiente garante as condições do benchmark

A pasta [`ambiente/`](ambiente/) não faz parte do roteiro, mas responde a uma pergunta que todo benchmark deveria responder: **como as condições foram controladas?**

- [`ambiente/infra/db-up.sh`](ambiente/infra/db-up.sh) sobe cada banco com a **configuração padrão**, numa máquina só dele, com um `node_exporter` ao lado.
- [`ambiente/infra/agente.py`](ambiente/infra/agente.py) é o agente que roda em cada máquina de banco e atende o hub: reinicia o InfluxDB com outras flags (E8), esvazia os caches do banco e do sistema operacional (X5) e entrega os arquivos Parquet (X2).
- [`ambiente/config/`](ambiente/config/) tem o Prometheus e os dashboards do Grafana que você usou durante os experimentos.

---

## Fechamento: a matriz de decisão

![Matriz de decisão com cinco eixos. Quem modela, evidência E1 e E4: o InfluxDB 3 Core tende a ganhar quando as fontes mudam sem aviso e ninguém quer escrever DDL; o ClickHouse, quando há quem modele, e ORDER BY e codecs levaram o disco de 18,1 para 10,8 bytes por ponto. Padrão de escrita, E2 e E3: InfluxDB para emissores que não fazem lote e aceitam cerca de 1 segundo de confirmação, ou no_sync com cerca de 1 ms; ClickHouse para lotes ou agrupamento no servidor, com async_insert padrão confirmando em cerca de 120 ms. Padrão de leitura, E6 a E9: InfluxDB para estado atual e janelas recentes, com Last Value Cache e buffer em memória; ClickHouse para histórico longo e analítico, 30 dias em cerca de 1 segundo, JOINs e window functions. Armazenamento, E1 e X2: InfluxDB quando o dado precisa ficar aberto em Parquet num object store; ClickHouse para desempenho em disco local com formato próprio. Edição e licença, E8 e E10: InfluxDB quando o Core basta, dado recente num nó, sem compactação nem DELETE de linhas; ClickHouse para histórico longo e completo em open source, com TTL, DROP PARTITION e DELETE. Conclusão: o ClickHouse substitui o InfluxDB em muitos casos, e a escolha é sobre qual trade-off o caso de uso quer pagar.](diagramas/03-matriz.svg)

1. Preencha a **matriz de decisão** em [`caderno/previsoes.md`](caderno/previsoes.md): para cada critério, anote **qual experimento** deu a evidência e **para que lado** ela aponta, com o seu número.
2. Compare com os seus palpites e com a resposta que você deu à pergunta do início. O que mudou?
3. Escolha **um** dos cinco casos em [`casos/estudos-de-caso.md`](casos/estudos-de-caso.md) e escreva meia página defendendo a sua escolha (ou a combinação dos dois), **citando os seus números**.

---

## Referências para aprofundamento

### ClickHouse
- [Documentação oficial](https://clickhouse.com/docs).
- [MergeTree](https://clickhouse.com/docs/engines/table-engines/mergetree-family/mergetree): parts, partições, índice esparso.
- [Asynchronous inserts](https://clickhouse.com/docs/optimize/asynchronous-inserts): o agrupamento de escritas no servidor.
- [Compression codecs](https://clickhouse.com/docs/sql-reference/statements/create/table#column_compression_codec): `Delta`, `Gorilla`, `ZSTD` e companhia.

### InfluxDB 3
- [Documentação do InfluxDB 3 Core](https://docs.influxdata.com/influxdb3/core/).
- [Referência do `influxdb3 serve`](https://docs.influxdata.com/influxdb3/core/reference/config-options/): WAL, snapshot, `gen1-duration`, `query-file-limit`.
- [Last Value Cache](https://docs.influxdata.com/influxdb3/core/admin/last-value-cache/) e [Distinct Value Cache](https://docs.influxdata.com/influxdb3/core/admin/distinct-value-cache/).
- [Core × Enterprise](https://docs.influxdata.com/influxdb3/core/#core-vs-enterprise).

### Benchmarks
- Gil Tene, *[How NOT to Measure Latency](https://www.youtube.com/watch?v=lJ8ydIuPFeU)*: a palestra que popularizou a *coordinated omission*.
- [ClickBench](https://benchmark.clickhouse.com/): um benchmark analítico público, e um bom exemplo de como a escolha da carga define o resultado.

---

## Apêndice: Execução Local

Fora do horário de aula, é possível rodar o laboratório numa máquina com Docker (`linux/amd64` ou `linux/arm64`, inclusive Macs com Apple Silicon).

> **Os números não são comparáveis aos da EC2.** Localmente, os dois bancos e o gerador dividem a mesma máquina, e o hardware é outro. As conclusões qualitativas (quem vence, ordem de grandeza) costumam se manter; os números absolutos, não.

```
git clone https://github.com/labzinho/clickhouse-influxdb-benchmark.git
cd clickhouse-influxdb-benchmark
docker compose up -d

```

Na primeira vez, o Docker baixa a imagem do hub (~2 GB). O código do harness não vem na imagem: o `compose.yaml` monta as pastas `bench/`, `sql/`, `dados/`, `caderno/` e `casos/` desta cópia do repositório, então o que você editar aqui é o que o hub executa. O serviço `historico` carrega a base `historico` sozinho e termina; acompanhe com `docker compose logs -f historico`.

Acesse a IDE em `http://localhost:8080` e o Grafana em `http://localhost:3000`, e siga o tutorial a partir do [Passo 3](#passo-3-acessar-a-ide).

Para encerrar e remover os containers (os dados dos dois bancos serão descartados):
```
docker compose down -v

```

---

## Parabéns!

Você comparou dois bancos colunares com os mesmos dados, nas mesmas condições, e chegou a uma resposta para a pergunta do início que vale mais do que "depende": **depende de quem modela, de como a escrita chega, de como a leitura acontece, de onde o dado precisa morar e de qual edição você pode usar**, e agora você tem números para cada um desses eixos.

Se tiver dúvidas ou sugestões, entre em contato.

Bom trabalho e até a próxima!

Prof. Barbosa
