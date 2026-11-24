"""E8. Histórico longo: média diária por site nos 30 dias."""
import time

from .. import config, gen, load
from ..dbs import ClickHouse, InfluxDB
from ..util import NodeSampler, Results, now, pct
from .e01 import ch_parts, influx_files


def _bench(fn, reps, warmup):
    err = None
    for _ in range(warmup):
        try:
            fn()
        except Exception as e:
            err = str(e)
            break
    if err:
        return [], err, None
    lat, r = [], None
    for _ in range(reps):
        t0 = now()
        r = fn()
        lat.append((now() - t0) * 1000)
    return lat, None, r


def carrega(ix):
    """--carregar: recria a base com os 30 dias de data/telemetria.parquet; o dado fica só na memória até o snapshot."""
    with ix.client() as c:
        c.delete("/api/v3/configure/database", params={"db": ix.db})
    t = gen.read()
    t0 = time.time()
    r = load.run(gen.lp_batches(t), ix.client, lambda c, b: ix.write(c, b), 16)
    print(f"  base {ix.db}: {t.num_rows:,} pontos em {time.time() - t0:.0f} s ({r['erros']} erros)".replace(",", " "))


def run(args):
    ch, ix = ClickHouse(), InfluxDB(db=args.database or config.HISTORICO_DB)
    res = Results("e08")
    targets = args.targets.split(",") if args.targets else ["telemetria_ingenua", "telemetria", "influxdb"]
    if getattr(args, "carregar", False) and "influxdb" in targets:
        carrega(ix)
    for tg in targets:
        if tg == "influxdb":
            q = config.sql("influxdb/e08.sql")
            fn, node, db = (lambda: ix.rows(q)), config.INFLUXDB_NODE, "influxdb"
            info = influx_files(ix)
            info = {"parquet_arquivos": info["arquivos"]}
        else:
            q = config.sql("clickhouse/e08.sql", table=tg)
            fn, node, db = (lambda q=q: ch.rows(q)), config.CLICKHOUSE_NODE, "clickhouse"
            info = {"parts": ch_parts(ch, tg)["parts"]}
        variant = args.label or (ix.db if tg == "influxdb" else tg)
        print(f"  {db} {variant}: {args.warmup} aquecimento + {args.reps} repetições...")
        with NodeSampler(node) as s:
            lat, err, ultimo = _bench(fn, args.reps, args.warmup)
        if err:
            print(f"   ERRO: {err}")
            res.add(db, variant, erro=err[:160], **info)
            continue
        rows = len(ultimo) if ultimo is not None else len(fn())
        p = pct(lat)
        res.add(db, variant, linhas_resultado=rows, p50_ms=p["p50"], p95_ms=p["p95"], p99_ms=p["p99"],
                **info, **s.summary())
    res.table(["linhas_resultado", "p50_ms", "p95_ms", "p99_ms", "parts", "parquet_arquivos", "cpu_avg_pct", "erro"])
    return res
