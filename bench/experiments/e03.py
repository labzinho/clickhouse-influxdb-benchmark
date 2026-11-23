"""E3. Frescor: depois que a escrita é confirmada, em quanto tempo ela aparece numa consulta?"""
import random
import time

from .. import config
from ..dbs import ClickHouse, InfluxDB
from ..util import NodeSampler, Results, pct
from .comum import jsonl, lp, pontos
from .e02 import CH_VARIANTS, IX_VARIANTS

MARCAS = 30


def _mede(write, visible, n=MARCAS, limite=10.0):
    ack, vis, primeira = [], [], 0
    for k in range(n):
        marca = f"marca-{random.randrange(10**9):09d}"
        t0 = time.perf_counter()
        write(marca)
        t_ack = time.perf_counter()
        ack.append((t_ack - t0) * 1000)
        tentativas = 0
        while True:
            tentativas += 1
            if visible(marca):
                vis.append((time.perf_counter() - t_ack) * 1000)
                primeira += tentativas == 1
                break
            if time.perf_counter() - t_ack > limite:
                vis.append(float("nan"))
                break
            time.sleep(0.002)
        time.sleep(0.2)  # espaça as marcas
    return ack, vis, primeira


def run(args):
    ch, ix = ClickHouse(), InfluxDB()
    # as marcas vão para uma tabela à parte, para não se misturarem aos sensores
    ch.exec(config.sql("clickhouse/telemetria.sql").replace("telemetria (", "frescor (", 1))
    res = Results("e03")
    wanted = args.variants.split(",") if args.variants else None
    with ch.client() as cc, ix.client() as ic:
        for variant, settings in CH_VARIANTS.items():
            if wanted and variant not in wanted:
                continue
            print(f"  clickhouse {variant}: {MARCAS} marcas...")

            def write(m, s=settings):
                ch.insert(cc, "frescor", jsonl(_marca(m)), "JSONEachRow", **s)

            def visible(m):
                return ch.exec(f"SELECT count() FROM frescor WHERE site = 'site-00' AND device_id = '{m}'",
                               cc).strip() != "0"
            with NodeSampler(config.CLICKHOUSE_NODE) as s:
                ack, vis, prim = _mede(write, visible)
            _add(res, "clickhouse", variant, ack, vis, prim)
        for variant, no_sync in IX_VARIANTS.items():
            if wanted and variant not in wanted:
                continue
            print(f"  influxdb {variant}: {MARCAS} marcas...")

            def write(m, ns=no_sync):
                ix.write(ic, lp(_marca(m), "frescor"), no_sync=ns)

            def visible(m):
                return ix.rows(f"SELECT count(*) AS n FROM frescor WHERE device_id = '{m}' "
                               f"AND time > now() - INTERVAL '5 minutes'", ic)[0]["n"] > 0
            ack, vis, prim = _mede(write, visible)
            _add(res, "influxdb", variant, ack, vis, prim)
    res.table(["ack_p50_ms", "visivel_p50_ms", "visivel_p99_ms", "na_1a_consulta_pct", "nunca_visivel"])
    return res


def _marca(m):
    p = pontos(1)[0]
    return [(m, "site-00") + p[2:]]


def _add(res, db, variant, ack, vis, prim):
    ok = [v for v in vis if v == v]
    a, v = pct(ack), pct(ok)
    res.add(db, variant, ack_p50_ms=a["p50"], visivel_p50_ms=v["p50"], visivel_p99_ms=v["p99"],
            na_1a_consulta_pct=100 * prim / len(vis), nunca_visivel=len(vis) - len(ok))
