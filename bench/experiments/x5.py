"""X5. Cache frio × quente: quanto da latência do E8 é disco?

Frio: antes de cada execução, o ClickHouse esvazia os caches dele (marcas e blocos descomprimidos) e o
InfluxDB é reiniciado (perde o cache de arquivos em memória); nas EC2, o agente de cada máquina também
esvazia o cache de páginas do sistema operacional. Quente: as mesmas consultas, repetidas em seguida.
"""
import httpx

from .. import config
from ..control import restart_influxdb
from ..dbs import ClickHouse, InfluxDB
from ..util import Results
from .comum import repete, resumo

FRIAS = 3


def _cache_do_so(agente):
    if config.CONTROL != "agent":
        return "não (execução local)"
    try:
        httpx.post(f"{agente}/drop-caches", timeout=60).raise_for_status()
        return "sim"
    except Exception as e:
        return f"falhou: {e}"


def run(args):
    ch, ix = ClickHouse(), InfluxDB(db=args.database or config.HISTORICO_DB)
    q_ch = config.sql("clickhouse/e08.sql", table="telemetria")
    q_ix = config.sql("influxdb/e08.sql")
    args_influx = ""
    if config.CONTROL == "agent":
        args_influx = httpx.get(f"{config.AGENT_URL}/status", timeout=10).json().get("args", "")
    else:
        try:
            args_influx = (config.Path(config.CONTROLE_DIR) / "influxdb.args").read_text().strip()
        except Exception:
            pass
    res = Results("x5")

    def esfria_ch():
        for c in ("SYSTEM DROP MARK CACHE", "SYSTEM DROP UNCOMPRESSED CACHE", "SYSTEM DROP QUERY CACHE"):
            ch.exec(c)
        return _cache_do_so(config.CLICKHOUSE_AGENT)

    def esfria_ix():
        restart_influxdb(args_influx.split())  # mesmas flags (ex.: --query-file-limit do E8)
        return _cache_do_so(config.AGENT_URL)

    for db, esfria, consulta in (("clickhouse", esfria_ch, lambda: ch.rows(q_ch)),
                                 ("influxdb", esfria_ix, lambda: ix.rows(q_ix))):
        frias, so = [], ""
        for _ in range(FRIAS):
            so = esfria()
            lat, err, _ = repete(consulta, 1, 0)
            if err:
                print(f"   {db}: {err[:200]}")
                break
            frias += lat
        quentes, err, _ = repete(consulta, args.reps, 1)
        f, q = resumo(frias), resumo(quentes)
        res.add(db, "frio", p50_ms=f["p50_ms"], max_ms=max(frias) if frias else float("nan"), cache_do_so_limpo=so)
        res.add(db, "quente", p50_ms=q["p50_ms"], max_ms=max(quentes) if quentes else float("nan"),
                erro=(err or "")[:120])
    res.table(["p50_ms", "max_ms", "cache_do_so_limpo", "erro"])
    return res
