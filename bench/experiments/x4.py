"""X4. Tamanho do lote: pontos/s com lotes de 1 a 100 mil pontos, nos dois bancos.

Cada tamanho roda por no máximo `--duration` segundos (padrão 20) com `--clients` clientes. Com lotes
pequenos, o InfluxDB padrão confirma cada lote em ~1 s, então a vazão cai junto com o lote; o ClickHouse
com async_insert (padrão) agrupa no servidor, e com async_insert=0 cada lote vira uma part.
"""
import threading
import time

from .. import config, gen
from ..dbs import ClickHouse, InfluxDB
from ..util import NodeSampler, Results

TABELA = "x4_lote"
TAMANHOS = (1, 10, 100, 1_000, 10_000, 100_000)


def _parts(ch):
    r = ch.rows(f"SELECT count() AS n FROM system.parts WHERE active AND table = '{TABELA}' "
                "AND database = currentDatabase()")
    return int(r[0]["n"])


def _roda(payloads, make_client, send, clientes, duracao, por_lote):
    enviados, erros, msg, lock = [0], [0], [""], threading.Lock()
    it = iter(payloads)
    fim = time.perf_counter() + duracao

    def w():
        with make_client() as c:
            while time.perf_counter() < fim:
                with lock:
                    b = next(it, None)
                if b is None:
                    return
                try:
                    send(c, b)
                    with lock:
                        enviados[0] += por_lote
                except Exception as e:
                    with lock:
                        erros[0] += 1
                        msg[0] = msg[0] or " ".join(str(e).split())[:90]

    t0 = time.perf_counter()
    th = [threading.Thread(target=w) for _ in range(clientes)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    return enviados[0], erros[0], msg[0], time.perf_counter() - t0


def run(args):
    ch, ix = ClickHouse(), InfluxDB()
    duracao = args.duration if args.duration != 60 else 20
    t = gen.read().slice(0, 2_000_000)
    res = Results("x4")
    variantes = [("clickhouse", "async_insert (padrão)", {}), ("clickhouse", "async_insert=0", {"async_insert": "0"}),
                 ("influxdb", "padrão", None)]
    for tam in TAMANHOS:
        sub = t.slice(0, min(t.num_rows, tam * 5000))  # até 5 mil lotes por tamanho: sobra para os 20 s
        arrow = gen.arrow_batches(sub, tam) if tam >= 1000 else None
        lp = None
        for db, nome, settings in variantes:
            if db == "clickhouse":
                ch.exec(f"DROP TABLE IF EXISTS {TABELA} SYNC")
                ch.exec(config.sql("clickhouse/telemetria.sql").replace("telemetria (", f"{TABELA} (", 1))
                if tam < 1000:  # lotes minúsculos: JSON, uma linha por ponto
                    from .comum import jsonl, pontos
                    corpos = [jsonl(pontos(tam)) for _ in range(5000)]
                    send = lambda c, b, s=settings: ch.insert(c, TABELA, b, "JSONEachRow", **s)
                else:
                    corpos = arrow
                    send = lambda c, b, s=settings: ch.insert(c, TABELA, b, **s)
                cli, node = ch.client, config.CLICKHOUSE_NODE
            else:
                with ix.client() as c:
                    c.delete("/api/v3/configure/table", params={"db": ix.db, "table": TABELA})
                lp = lp or gen.lp_batches(sub, tam, measurement=TABELA)
                corpos, send, cli, node = lp, lambda c, b: ix.write(c, b), ix.client, config.INFLUXDB_NODE
            print(f"  lote {tam:>6}: {db} {nome}...")
            with NodeSampler(node) as s:
                n, err, msg, seg = _roda(corpos, cli, send, args.clients, duracao, tam)
            extra = {"parts_ativas": _parts(ch)} if db == "clickhouse" else {}
            res.add(db, f"lote {tam:>6} · {nome}", pontos_s=n / seg, lotes_s=n / tam / seg, erros=err,
                    **extra, **s.summary(), erro=msg)
    ch.exec(f"DROP TABLE IF EXISTS {TABELA} SYNC")
    with ix.client() as c:
        c.delete("/api/v3/configure/table", params={"db": ix.db, "table": TABELA})
    res.table(["pontos_s", "lotes_s", "erros", "parts_ativas", "cpu_avg_pct", "erro"])
    return res
