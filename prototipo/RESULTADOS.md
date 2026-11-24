# Protótipo: resultados (22/11/2026)

Execução do harness (`bench/`) em E0, E1, E2 e E8, primeiro no brubeck (Docker local, 12 vCPU) e depois na AWS, na conta pessoal, em us-east-1.

**Ambiente AWS:** 3 × `m5.xlarge` (4 vCPU, 16 GiB) na mesma subnet de `us-east-1a`, Ubuntu 24.04, EBS gp3 de 30 GB.
- Uma máquina por banco (ClickHouse e InfluxDB), cada uma com `node_exporter`.
- Um hub com o harness.
- Ligadas de 19:28 a 21:34 UTC. Custo estimado: **US$ 1,26**. Tudo foi removido depois, e o inventário da conta conferiu com o de antes.

**Versões:**
- `clickhouse/clickhouse-server:26.10.4.207`
- `influxdb:3.12.3-core` (`--without-auth`)
- `prom/node-exporter:v1.10.2`

**Configuração:** padrão nos dois bancos, exceto onde está indicado.

**Dados:** `bench gen`, com 500 devices × 30 dias × 1 ponto a cada 2 min, dá **10,8 milhões de linhas** (Parquet de 138 MiB, gerado em 4,5 s). Os devices não são sincronizados: cada um tem sua fase e um jitter de ±200 ms, e o tempo é carimbado em ms.

Os CSVs brutos da AWS estão em [`resultados-aws/`](resultados-aws/).

---

## E0. Calibração (hub → endpoint nulo, nginx `return 204`, 16 clientes)

| Formato | pontos/s | MiB/s |
|---|---|---|
| Line Protocol | 8,26 mi | 1.059 |
| ArrowStream | 9,54 mi | 656 |

O gerador envia mais de 5× o que o banco mais rápido aceitou no E1. **O hub não é o gargalo.**

## E1. Carga em lote (lotes de 10 mil linhas, 16 clientes)

| Destino | pontos/s | tempo | p50 do lote | CPU do servidor | bytes/ponto |
|---|---|---|---|---|---|
| CH `telemetria_ingenua` (`ORDER BY time`, LZ4) | 1,45 mi | 7,4 s | 95 ms | 61 % | 18,0 |
| CH `telemetria_gorilla` (ORDER BY série, Gorilla+ZSTD) | 0,95 mi | 11,3 s | 153 ms | 34 % | **18,8** |
| CH `telemetria` (ORDER BY série, Delta+ZSTD) | 1,00 mi | 10,8 s | 147 ms | 32 % | **10,7** |
| InfluxDB | 0,16 mi | 67,7 s | **1.000 ms** | 34 % | 19,0 (depois do snapshot, medido no local) |

**Achados:**
1. **O Gorilla piora os dados.** Nesta telemetria, os floats são ruidosos e arredondados (temperatura com 2 casas, vibração com 3). Assim o Gorilla+ZSTD fica *maior* que o LZ4 padrão do ingênuo. Na coluna `vibracao`, por exemplo, o tamanho passa de 2,6 para 7,8 B/ponto. Para estes dados, o melhor é ZSTD nos floats e `Delta` no tempo.
   - Ganhos por coluna (local, depois de `OPTIMIZE FINAL`): `device_id` cai de 1,5 para 0,01 B, só pelo `ORDER BY` por série; `time` cai de 4,0 para 2,9 B com Delta; `bateria` cai de 1,9 para 0,2 B.
   - O `ORDER BY` por série sozinho, com LZ4, já dá 13,9 B/ponto.
   - **Proposta:** o "ajustado" passa a ser Delta+ZSTD, e a tabela com Gorilla vira a "pegadinha" do E1 (prever → medir → explicar).
2. **No InfluxDB, a vazão mede a concorrência, não o banco.** Cada lote espera o flush do WAL (~1 s), então a vazão fica perto de clientes × lote / 1 s: 4 clientes dão 42 mil pontos/s, 16 clientes dão 159 mil pontos/s. O servidor fica com 34 % de CPU. É o E2 aparecendo já no E1.
3. **No ClickHouse 26.10, `async_insert=1` já é o padrão**, com `wait_for_async_insert=1` e timeout adaptativo de 50 a 200 ms. A proposta e o diagrama 01b tratavam isso como opcional (já corrigido).
4. **O InfluxDB não grava Parquet depois da carga.** Os 10,8 milhões de pontos ficam no buffer em memória e no WAL: 2,4 GiB de RAM e 795 MB de WAL em disco. O snapshot só acontece com **600 arquivos de WAL, 1 h de idade (`--force-snapshot-max-age`) ou 50 % da memória**, e não a cada `gen1-duration`. A `gen1-duration` (10 min) define apenas o tamanho da janela de cada arquivo. Uma hora depois da carga, o snapshot gravou **4.320 arquivos** (30 dias × 144 janelas) em cerca de 8 s, totalizando 205 MB (19,0 B/ponto). O WAL de ~800 MB continua em disco.

## E2. Escrita pequena e frequente (200 sensores × 1 ponto por requisição por segundo, 60 s, 10 s de aquecimento)

Para cada variação há duas latências:
- **confirmação:** do envio até a resposta;
- **atraso:** do instante planejado até a resposta (inclui a fila, ou seja, trata a coordinated omission).

| Variação | ok/s | confirmação p50 | p99 | atraso p50 | p99 | CPU | pico de parts por partição |
|---|---|---|---|---|---|---|---|
| CH `async_insert=0` (síncrono) | 200 | 5,1 ms | 82 ms | 5,2 ms | 82 ms | **55 %** | **40** |
| CH `async_insert=1, wait=1` (**padrão**) | 200 | 118 ms | 213 ms | 118 ms | 214 ms | 16 % | 7 |
| CH `async_insert=1, wait=0` | 200 | 1,6 ms | 2,7 ms | 1,6 ms | 2,8 ms | 13 % | 8 |
| InfluxDB padrão | 195 | **991 ms** | 1.130 ms | 1.482 ms | 2.242 ms | 0,9 % | — |
| InfluxDB `no_sync=true` | 200 | 0,9 ms | 1,4 ms | 0,9 ms | 1,6 ms | 0,4 % | — |

**Achados:**
1. **O INSERT síncrono não derruba o servidor (risco 4 resolvido).** A 200 inserts/s, os merges acompanham: o pico foi de ~40 parts por partição, longe do `parts_to_delay_insert` (1.000) e do `parts_to_throw_insert` (3.000). O custo aparece na CPU, que fica de 3 a 4× maior que no async por causa dos merges. Para mostrar "too many parts" em aula, seria preciso mais sensores ou mais tempo; está registrado como extra.
2. **InfluxDB padrão: confirmação de ~1 s e atraso que não se recupera.** Um sensor que espera a confirmação antes do próximo envio, com confirmação ≈ intervalo, fica preso ao ciclo do flush. Bastam 2 s de atraso na partida para ele nunca mais recuperar (na primeira rodada, sem folga na partida, o atraso p50 foi de 2,9 s). Dá uma ótima demonstração de *coordinated omission*, e o README deve mostrar as duas colunas. No local, com o envio dessincronizado, a confirmação p50 foi de 586 ms.
3. O par `async_insert wait=0` × `no_sync=true` mostra a mesma troca nos dois bancos: latência baixa em troca de durabilidade.
4. **Correção no harness:** um `httpx.AsyncClient` com 200 requisições lentas em voo virou o gargalo (p50 falso de 106 s no local). Agora há uma thread por sensor, cada uma com sua conexão. Vale um parágrafo na seção 1.8 da proposta: até o cliente de benchmark precisa ser calibrado.

## E8. Histórico longo (média diária por site nos 30 dias; 310 linhas de resultado)

| Alvo | p50 | p95 | CPU | Observação |
|---|---|---|---|---|
| CH ingênuo | 448 ms | 467 ms | 92 % | 8 parts |
| CH Gorilla | 459 ms | 468 ms | 92 % | 113 parts |
| CH ajustado | **414 ms** | 432 ms | 91 % | 111 parts |
| InfluxDB, dados **só na memória** (antes do snapshot) | **176.757 ms (2 min 57 s)** | — | 26 % (≈ 1 vCPU) | `cannot split dedup operation, fanout too wide n_split=4320 max_dedup_split=100` |
| InfluxDB, Parquet, `--query-file-limit` padrão | **recusa** | — | — | `Query would scan 432 Parquet files, exceeding the file limit` |
| InfluxDB, Parquet, `--query-file-limit 5000` | **1.525 ms** | 1.545 ms | 77 % | `cannot use pre-sorted parquet files, fan-out too wide n_files=4310 max_parquet_fanout=1000` |

No local (12 vCPU), os números foram: CH ajustado 115 ms; InfluxDB em memória 128 s; InfluxDB Parquet com limite de 5.000, 478 ms.

**Achados:**
1. **O limite de 432 arquivos existe** (a mensagem de erro cita 432), mas `influxdb3 serve --help-all` não mostra o padrão. A documentação estava certa.
2. **A premissa "Parquet = lento" cai de novo, ao contrário.** Para uma consulta que cobre muitas janelas, o buffer em memória é **~115× mais lento** que os mesmos dados em Parquet: 177 s contra 1,5 s. A deduplicação sobre 4.320 pedaços não se divide e roda em ~1 vCPU. O buffer é ótimo para o dado *recente* (E3, E6 e E7), não para histórico carregado em lote.
3. **O ClickHouse não precisou de nada:** 0,4 s com qualquer DDL. Aqui o tuning quase não muda a latência; o ganho dele é em disco (E1). Com 4 vCPU, o ClickHouse fica limitado por CPU (92 %).
4. Mesmo com o limite aumentado, o Core fica ~3,7× mais lento que o ClickHouse nessa consulta, e o log diz por quê: arquivos demais para usar a ordenação, ou seja, falta compactação (só no Enterprise).

---

## O que muda na proposta

| Onde | Mudança |
|---|---|
| 1.3 e diagrama 01b | `async_insert` é o **padrão** no ClickHouse 26.10. O snapshot do InfluxDB acontece com 600 WAL, 1 h ou 50 % da RAM, e a `gen1-duration` (10 min) é só a janela de cada arquivo. |
| 1.5 e 5.3 (DDL) | Ajustado = `ORDER BY (site, device_id, time)` + `Delta, ZSTD` no tempo + `ZSTD` nos floats. A tabela Gorilla vira variação do E1. |
| 1.8 | Acrescentar: o cliente de benchmark também é calibrado (threads × async) e há duas latências no E2 (confirmação × atraso). |
| E1 | Três tabelas no ClickHouse. A vazão do InfluxDB depende de clientes × lote. O disco do InfluxDB só é medido depois do snapshot. |
| E8 | Três estados do InfluxDB: memória → recusa por limite → limite aumentado. Exige que o histórico esteja persistido antes da aula (ver abaixo). |
| Risco 2 | **Resolvido com decisão:** o `launch-lab.sh` carrega o histórico no boot da máquina do InfluxDB, e o snapshot forçado ocorre 1 h depois. Como a Parte I dura ~50 min e o E8 fica no fim, ele chega persistido. Alternativa didática: o aluno roda o E8 nos dois estados. |
| Risco 4 | **Resolvido:** o síncrono a 200/s não derruba; o custo é CPU. |
| Risco 1 | Não validado: a conta usada foi a pessoal, não a do Academy. |
| Reinício do InfluxDB com flag (E8) | O aluno só abre o hub, que precisa de um jeito de reiniciar o InfluxDB com `--query-file-limit`. Opções: chave SSH do hub para as máquinas de banco (gerada no `launch-lab.sh`) ou um endpoint de controle. A decisão fica para o `launch-lab.sh`. |

## Conferido depois (com `clickhouse local` 26.10.4.207)

- `input_format_skip_unknown_fields` vale **1 por padrão**: um JSON com o campo `pressao`, que não está na tabela, é aceito, e o campo é **descartado em silêncio**. Com `0`, o lote é recusado (`Unknown field found while parsing JSONEachRow format: pressao`).
- Um valor de tipo errado (`"temperatura":"erro"`) recusa o lote inteiro (`CANNOT_PARSE_NUMBER`), já que `input_format_allow_errors_num=0`.
- Consequência para o E4 e a seção 1.5: o descarte silencioso é o **comportamento padrão**, não um ajuste opcional. A proposta e o diagrama 01d já foram corrigidos.

## Conferido no desenvolvimento de E3 a E10 (local, InfluxDB 3.12.3 e ClickHouse 26.10.4)

- **O InfluxDB 3 Core aceita no máximo 5 bases** (`Adding a new database would exceed limit of 5 databases`); as bases apagadas não contam. Por isso o harness usa tabelas dentro da base `bench` e só cria a `historico` e a `e10`.
- **A retenção pode ser alterada** depois da criação (`influxdb3 update database --retention-period`, ou `PUT /api/v3/configure/database`). Ela é aplicada **na consulta**: um ponto mais antigo que a retenção é aceito na escrita mas não aparece, e, se a retenção aumentar, ele **reaparece**. A proposta dizia "imutável" (corrigido).
- **Não há DELETE de linhas** no Core: `DML not supported: Delete`. Apagar tabela e base funciona, e a base apagada vira `<nome>-<data>` (deleção lógica).
- **O Last Value Cache só é preenchido por escritas novas**: criado sobre uma tabela com dados, ele começa vazio.
- **`no_sync=true` desloca a latência**: a escrita é confirmada em ~3 ms, mas o ponto só aparece na consulta ~800 ms depois, no flush do WAL. O mesmo vale para o `async_insert` sem espera do ClickHouse (~2 ms × ~20 ms).
- **ClickHouse com erro de digitação no nome de um campo:** o campo é descartado e a linha é gravada com `temperatura = 0`, o valor padrão do tipo.
- **E6 (local):** InfluxDB sem cache 883 ms; Last Value Cache 38 ms; ClickHouse `argMax` 49 ms; materialized view 14 ms.
- **E7 (local, máquina compartilhada):** o InfluxDB ficou bem mais lento que o ClickHouse no dashboard recente (p50 de 1,9 s × 25 ms com 10 usuários). Precisa ser confirmado nas EC2 antes de virar conclusão.

## Extras X1 a X5 (local, containers presos a 8 núcleos)

- **X1, 1 milhão de séries:** a **consulta ao Last Value Cache** (`SELECT count(*) FROM last_cache(...)`) levou o InfluxDB de 2 GB para 12,5 GB em 6 s, e ele foi morto por falta de memória: primeiro sem limite (29 GB de memória residente, numa máquina de 30 GB), depois com limite de 14 GB. A carga e o `GROUP BY` ficaram abaixo de 2 GB. Com 100 mil séries, a mesma consulta levou 3,3 s. Como isso derrubaria o InfluxDB da aula (`m5.xlarge`, 16 GB), o X1 pula essa consulta acima de 100 mil séries, a não ser com `--arriscar-lvc`. O servidor volta sozinho depois do OOM (~12 s, relendo o WAL).
- **X1, resto:** ClickHouse com 1,29 milhão de pontos/s e 19,7 bytes/ponto (`String`) × 0,96 milhão e 20,2 (`LowCardinality`): acima de ~10 mil valores, o `LowCardinality` piora. `GROUP BY device_id` em 1 h: ClickHouse 1,6 s, InfluxDB 2,0 s.
- **X2:** os 144 arquivos Parquet de um dia da base `historico` (6,5 MiB), copiados e lidos pelo DuckDB, dão exatamente as mesmas 359.999 linhas que o SQL do InfluxDB (12 ms × 44 ms). Colunas: `device_id`, `modelo`, `site` (VARCHAR), os fields (DOUBLE) e `time` (TIMESTAMP_NS). O export do mesmo dia do ClickHouse em Parquet ocupa 3,8 MiB.
- **X3 (pedidos):** recente parecido nos dois (~12 ms); receita diária em 30 dias, ClickHouse 62 ms × InfluxDB 488 ms.
- **X4:** com o `async_insert` padrão e `wait=1`, o ClickHouse confirma cada lote em ~200 ms, então 8 clientes fazem ~40 lotes/s, qualquer que seja o tamanho; com `async_insert=0`, ~800 lotes/s com lotes pequenos (e mais parts). O InfluxDB confirma ~8 lotes/s com 8 clientes (o flush de 1 s). **Lotes de 100 mil pontos são recusados pelo InfluxDB**: passam de 10 MB, o `--max-http-request-size` padrão.
- **X5:** localmente, sem limpar o cache do sistema operacional, frio ≈ quente nos dois (o InfluxDB reiniciado, 622 × 599 ms). O efeito do disco só aparece nas EC2, onde o agente esvazia o cache de páginas.

## Ensaio completo com o `launch-lab.sh` (23 e 24/11/2026)

O `launch-lab.sh` rodou sem alterações de fluxo na conta pessoal (3 × m5.xlarge, us-east-1), com `REPO_TARBALL` apontando para um tarball temporário no S3, `INSTANCE_PROFILE=""`, `KEY_NAME` (novo, para o SSH do ensaio), `EXTRA_TAGS` e `AUTO_TERMINATE_MIN`. Os logs e CSVs estão em [`resultados-ensaio/`](resultados-ensaio/) (os CSVs da parte A se perderam com a instância; as tabelas estão em `seq-a.log`).

| | 23/11 (parte A: E2 a E7) | 24/11 (parte B: gen, E0, E1, E8 a E10, X1 a X5) |
|---|---|---|
| Boot até o histórico carregado | ~5 min | ~5 min |
| Custo (Cost Explorer) | US$ 2,02 (a parte B se perdeu: ver abaixo) | ~US$ 0,90 (1 h 30 min) |

**Achados do ensaio**
- **O ambiente funciona de ponta a ponta:** IDE (8080), Grafana (3000, três datasources, dois dashboards), Prometheus com os dois `node_exporter`, agente nas máquinas dos bancos (`restart`, `drop-caches`, `arquivo`).
- **O histórico só vira Parquet ~1 h depois do boot** (às 10:31 para uma carga às 09:31): o E8 tem de esperar por isso. O README agora avisa para planejar a aula pelo relógio.
- **O snapshot persiste tudo o que está no buffer**, inclusive a base `bench` do E1. Na sequência do aluno, as escritas do E2 ao E7 disparam snapshots, e o antigo E8.3 ("rode na base `bench` se não passou 1 h desde o E1") mediria Parquet, não memória. O E8.3 passou a usar `--carregar` (recarrega 30 dias numa base `memoria`) com o snapshot suspenso por `bench restart influxdb --wal-files-per-snapshot 100000 --force-snapshot-max-age 24h`: 175 s com 0 arquivos Parquet, como no protótipo.
- **E2:** com os sensores dessincronizados, a confirmação padrão do InfluxDB é ~0,5 s no p50 e ~1 s no p99 (o protótipo mostrava ~1 s por causa dos sensores sincronizados com o flush).
- **E7:** o InfluxDB já satura com 10 usuários (2,5 de 8 consultas/s, CPU em 100 %); o ClickHouse atende 10 com folga e satura com 50.
- **E9:** ClickHouse 50 a 280 ms; InfluxDB 0,8 a 1,8 s, com o histórico em Parquet. No ensaio local, com os pedidos ainda na memória, o InfluxDB levava ~50 s.

**Bugs encontrados e corrigidos**
- **X1 via só 25 % das séries:** o gerador arredondava o fim dos dados para o passo, que com 1 ponto por série é de 1 h; a "última hora" da consulta cortava 75 %. O E5 gera agora 50 min terminando no instante da carga. Com a correção, o X1 mostra 1 milhão de grupos.
- **E8 quebrava quando o InfluxDB recusava a consulta** (retorno do caminho de erro). E o E8 rodava a consulta uma vez a mais só para contar as linhas: no E8.3 eram 3 min a mais.
- **`bench run` sem o `bench gen` antes** dava um traceback; agora diz para rodar o `bench gen`.
- **Primeira tentativa da parte B (23/11):** não terminou antes do autoencerramento, e o log estava na instância. Na repetição, cada passo ganhou timeout e o log foi copiado para fora a cada minuto. A causa não foi confirmada; a mais provável é o E8 ter rodado contra o histórico ainda na memória (12 execuções de ~3 min).
