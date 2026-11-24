"""E5. Cardinalidade em degraus: o mesmo volume de pontos (1 h), com cada vez mais séries."""
import time

import httpx

from .. import config, gen, load
from ..dbs import ClickHouse, InfluxDB
from ..util import NodeSampler, Results, _scrape
from .comum import lp, pontos, repete, resumo
from .e01 import ch_parts

PONTOS = 1_800_000


def _mem(url):
    try:
        return _scrape(url)[2] / 2**30
    except Exception:
        return float("nan")


def run(args):
    ch = ClickHouse()
    res = Results("e05")
    ddl = config.sql("clickhouse/telemetria.sql")
    for s in [int(x) for x in args.series.split(",")]:
        por_serie = PONTOS // s
        # 50 min terminando agora (sem arredondar para o passo, que chega a 1 h com 1 milhão de séries):
        # assim todos os pontos ainda estão dentro da "última hora" da consulta, minutos depois da carga
        t = gen.telemetria(devices=s, step_s=3000 / por_serie, span_s=3000, seed=7, end_ns=time.time_ns())
        print(f"  {s:,} séries × {por_serie} pontos = {t.num_rows:,} pontos".replace(",", " "))

        # ---------------- ClickHouse: device_id String × LowCardinality(String)
        arrow = gen.arrow_batches(t, args.batch)
        for sufixo, tipo in (("", "String"), ("_lc", "LowCardinality(String)")):
            tab = f"card_{s}{sufixo}"
            ch.exec(f"DROP TABLE IF EXISTS {tab} SYNC")
            ch.exec(ddl.replace("telemetria (", f"{tab} (", 1).replace("device_id   String", f"device_id   {tipo}"))
            print(f"  [{time.strftime('%T')}] ClickHouse {tab}: carga", flush=True)
            m0 = _mem(config.CLICKHOUSE_NODE)
            with NodeSampler(config.CLICKHOUSE_NODE) as smp:
                r = load.run(arrow, ch.client, lambda c, b, tb=tab: ch.insert(c, tb, b), args.clients)
            ch.exec(f"OPTIMIZE TABLE {tab} FINAL")
            p = ch_parts(ch, tab)
            q = config.sql("clickhouse/e05.sql", table=tab)
            lat, err, rows = repete(lambda: ch.rows(q), args.reps, args.warmup)
            res.add("clickhouse", f"{s} séries, device_id {tipo.split('(')[0]}", pontos_s=t.num_rows / r["segundos"],
                    bytes_por_ponto=p["disco"] / p["linhas"], ram_delta_gib=_mem(config.CLICKHOUSE_NODE) - m0,
                    group_by_p50_ms=resumo(lat)["p50_ms"], grupos=len(rows or []), erro=err or "")
        del arrow

        # ---------------- InfluxDB
        ix, tab = InfluxDB(), f"card_{s}"
        with ix.client() as c:
            c.delete("/api/v3/configure/table", params={"db": ix.db, "table": tab})
        lps = gen.lp_batches(t, args.batch, measurement=tab)
        print(f"  [{time.strftime('%T')}] InfluxDB: carga", flush=True)
        m0 = _mem(config.INFLUXDB_NODE)
        r = load.run(lps, ix.client, lambda c, b: ix.write(c, b), args.clients)
        del lps
        m1 = _mem(config.INFLUXDB_NODE)
        q = config.sql("influxdb/e05.sql", table=tab)
        print(f"  [{time.strftime('%T')}] InfluxDB: GROUP BY device_id", flush=True)
        lat, err, rows = repete(lambda: ix.rows(q), args.reps, args.warmup)
        # Last Value Cache: só é preenchido por escritas novas, então mandamos uma "batida" com todas as séries
        print(f"  [{time.strftime('%T')}] InfluxDB: Last Value Cache", flush=True)
        with ix.client() as c:
            c.post("/api/v3/configure/last_cache", json={"db": ix.db, "table": tab, "name": "lvc",
                                                          "key_columns": ["device_id"], "count": 1, "ttl": 3600})
            m2 = _mem(config.INFLUXDB_NODE)
            for i in range(0, s, 10_000):
                ix.write(c, lp([(f"dev-{k:05d}",) + p[1:] for k, p in enumerate(pontos(min(10_000, s - i)), start=i)], tab))
            time.sleep(2)
        if s > 100_000 and not getattr(args, "arriscar_lvc", False):
            # no teste do protótipo, esta consulta com 1 milhão de séries levou o InfluxDB de 2 para 12,5 GB
            # em 6 s, e o servidor foi morto por falta de memória (OOM). Só roda com --arriscar-lvc.
            lvc_lat, lvc_err, lvc_rows = [], "consulta ao LVC pulada (derrubou o servidor no teste; use --arriscar-lvc)", None
            m3 = m2
        else:
            with ix.client() as c:
                lvc_lat, lvc_err, lvc_rows = repete(
                    lambda: ix.rows(f"SELECT count(*) AS n FROM last_cache('{tab}', 'lvc')", c), args.reps, args.warmup)
            m3 = _mem(config.INFLUXDB_NODE)
        res.add("influxdb", f"{s} séries", pontos_s=t.num_rows / r["segundos"], ram_delta_gib=m1 - m0,
                group_by_p50_ms=resumo(lat)["p50_ms"], grupos=len(rows or []),
                lvc_series=(lvc_rows or [{"n": 0}])[0]["n"], lvc_p50_ms=resumo(lvc_lat)["p50_ms"],
                lvc_ram_delta_gib=m3 - m2, erro=err or lvc_err or "")

    # libera a memória e o disco para os próximos experimentos
    for s in [int(x) for x in args.series.split(",")]:
        for sufixo in ("", "_lc"):
            ch.exec(f"DROP TABLE IF EXISTS card_{s}{sufixo} SYNC")
        httpx.delete(f"{InfluxDB().url}/api/v3/configure/table", params={"db": InfluxDB().db, "table": f"card_{s}"},
                     timeout=60)
    res.table(["pontos_s", "bytes_por_ponto", "ram_delta_gib", "group_by_p50_ms", "grupos", "lvc_series",
               "lvc_p50_ms", "lvc_ram_delta_gib", "erro"])
    return res
