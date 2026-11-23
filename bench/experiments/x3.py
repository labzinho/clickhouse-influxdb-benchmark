"""X3. As perguntas de E6 a E8 (último valor, janela recente, histórico) sobre pedidos, não sobre telemetria."""
from .. import config
from ..dbs import ClickHouse, InfluxDB
from ..util import NodeSampler, Results
from .comum import repete, resumo
from .e09 import _prepara_clickhouse, _prepara_influxdb


def run(args):
    ch, ix = ClickHouse(), InfluxDB(db=args.database or config.HISTORICO_DB)
    _prepara_clickhouse(ch, args)
    _prepara_influxdb(ix, args)
    res = Results("x3")
    for db, banco, qs, node in (("clickhouse", ch, config.sqls("clickhouse/x3.sql"), config.CLICKHOUSE_NODE),
                                ("influxdb", ix, config.sqls("influxdb/x3.sql"), config.INFLUXDB_NODE)):
        for nome, q in qs.items():
            print(f"  {db} {nome}...")
            with NodeSampler(node) as s:
                lat, err, rows = repete(lambda: banco.rows(q), args.reps, args.warmup)
            res.add(db, nome, linhas=len(rows or []), **resumo(lat), **s.summary(), erro=(err or "")[:120])
    res.table(["linhas", "p50_ms", "p95_ms", "p99_ms", "cpu_avg_pct", "erro"])
    return res
