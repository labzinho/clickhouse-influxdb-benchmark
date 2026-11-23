"""E10. Retenção e deleção: manter só os dias recentes e apagar os dados de um sensor."""
import time

import httpx

from .. import config, gen
from ..dbs import ClickHouse, DBError, InfluxDB
from ..util import Results
from .comum import lp, pontos

DB = "e10"       # a retenção do InfluxDB é definida por base
TABELA = "telemetria_e10"


def _ix_count(ix, c):
    return ix.rows("SELECT count(*) AS n FROM telemetria", c)[0]["n"]


def influxdb(res):
    ix = InfluxDB(db=DB)
    agora = time.time_ns()
    hora = 3600 * 1_000_000_000
    with ix.client() as c:
        c.delete("/api/v3/configure/database", params={"db": DB})
        r = c.post("/api/v3/configure/database", json={"db": DB, "retention_period": "1h"})
        res.add("influxdb", "1. cria a base com retenção de 1 h", resultado=f"HTTP {r.status_code}", detalhe="")

        # 500 sensores agora e os mesmos 500 há 2 h
        ix.write(c, lp(pontos(500, agora)) + b"\n" + lp(pontos(500, agora - 2 * hora)))
        res.add("influxdb", "2. grava 500 pontos de agora e 500 de 2 h atrás", resultado=f"{_ix_count(ix, c)} visíveis",
                detalhe="a escrita dos pontos antigos foi aceita, mas eles não aparecem")

        r = c.put("/api/v3/configure/database", json={"db": DB, "retention_period": "3h"})
        n = _ix_count(ix, c)
        det = ("os pontos de 2 h atrás REAPARECERAM: a retenção é aplicada na consulta" if n > 500
               else "os pontos de 2 h atrás não voltam")
        res.add("influxdb", "3. aumenta a retenção para 3 h", resultado=f"{n} visíveis", detalhe=f"HTTP {r.status_code}; {det}")

        t0 = time.perf_counter()
        try:
            ix.rows("DELETE FROM telemetria WHERE device_id = 'dev-00007'", c)
            resultado, det = "aceito", ""
        except Exception as e:
            resultado, det = "recusado", " ".join(str(e).split())[:110]
        res.add("influxdb", "4. DELETE FROM ... WHERE device_id = 'dev-00007'", resultado=resultado, detalhe=det)

        t0 = time.perf_counter()
        r = c.delete("/api/v3/configure/table", params={"db": DB, "table": "telemetria"})
        res.add("influxdb", "5. apaga a tabela inteira", resultado=f"HTTP {r.status_code}",
                detalhe=f"{(time.perf_counter() - t0) * 1000:.0f} ms; é a menor unidade que dá para apagar")
        c.delete("/api/v3/configure/database", params={"db": DB})


def clickhouse(res):
    ch = ClickHouse()
    ch.exec(f"DROP TABLE IF EXISTS {TABELA} SYNC")
    ch.exec(config.sql("clickhouse/telemetria.sql").replace("telemetria (", f"{TABELA} (", 1))
    t = gen.telemetria(days=3, seed=3)  # 3 dias × 500 sensores
    with ch.client() as c:
        for b in gen.arrow_batches(t, 200_000):
            ch.insert(c, TABELA, b)
    ch.exec(f"OPTIMIZE TABLE {TABELA} FINAL")

    def n():
        return int(ch.exec(f"SELECT count() FROM {TABELA}").strip())

    def passo(nome, sql, detalhe=""):
        antes = n()
        t0 = time.perf_counter()
        try:
            ch.exec(sql)
            r = "ok"
        except DBError as e:
            r, detalhe = "erro", " ".join(str(e).split())[:110]
        ms = (time.perf_counter() - t0) * 1000
        res.add("clickhouse", nome, resultado=r, detalhe=f"{antes} → {n()} linhas em {ms:.0f} ms. {detalhe}".strip())

    passo("1. DELETE FROM ... WHERE device_id = 'dev-00007'",
          f"DELETE FROM {TABELA} WHERE device_id = 'dev-00007'", "lightweight delete: marca as linhas")
    dia = ch.exec(f"SELECT min(partition) FROM system.parts WHERE active AND table = '{TABELA}' "
                  "AND database = currentDatabase()").strip()
    passo(f"2. ALTER TABLE ... DROP PARTITION '{dia}'", f"ALTER TABLE {TABELA} DROP PARTITION '{dia}'",
          "apaga o dia inteiro (arquivos)")
    passo("3. MODIFY TTL: guardar só 1 dia", f"ALTER TABLE {TABELA} MODIFY TTL toDateTime(time) + INTERVAL 1 DAY "
          "SETTINGS materialize_ttl_after_modify = 1, mutations_sync = 2", "a regra vale daqui em diante")
    ch.exec(f"DROP TABLE IF EXISTS {TABELA} SYNC")


def run(args):
    res = Results("e10")
    print("  InfluxDB...")
    influxdb(res)
    print("  ClickHouse...")
    clickhouse(res)
    res.table(["resultado", "detalhe"])
    return res
