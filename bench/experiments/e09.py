"""E9. SQL analítico com JOIN: pedidos × clientes, nos dois bancos."""
import pyarrow as pa
import pyarrow.parquet as pq

from .. import config, gen, load
from ..dbs import ClickHouse, InfluxDB
from ..util import NodeSampler, Results
from .comum import repete, resumo

DDL = """
CREATE TABLE IF NOT EXISTS pedidos (
  time DateTime64(9), pedido_id UInt64, cliente_id UInt64, produto LowCardinality(String),
  departamento LowCardinality(String), quantidade UInt8, preco Float64
) ENGINE = MergeTree ORDER BY (departamento, time);
CREATE TABLE IF NOT EXISTS clientes (
  id UInt64, nome String, cidade String, uf LowCardinality(String)
) ENGINE = MergeTree ORDER BY id;
CREATE DICTIONARY IF NOT EXISTS dic_clientes (id UInt64, nome String, uf String)
PRIMARY KEY id SOURCE(CLICKHOUSE(TABLE 'clientes' USER '{user}' PASSWORD '{senha}'))
LAYOUT(HASHED()) LIFETIME(0)
"""


def _prepara_clickhouse(ch, args):
    for stmt in DDL.format(user=config.CLICKHOUSE_USER, senha=config.CLICKHOUSE_PASSWORD).split(";"):
        ch.exec(stmt)
    if int(ch.exec("SELECT count() FROM pedidos").strip()) == 0:
        p = pq.read_table(gen.path("pedidos")) if gen.path("pedidos").exists() else gen.pedidos()
        print(f"  ClickHouse: carregando {p.num_rows:,} pedidos e os clientes...".replace(",", " "))
        load.run(gen.arrow_batches(p, 100_000), ch.client, lambda c, b: ch.insert(c, "pedidos", b), args.clients)
        with ch.client() as c:
            ch.insert(c, "clientes", gen.arrow_batches(gen.clientes(), 20_000)[0])
        ch.exec("SYSTEM RELOAD DICTIONARY dic_clientes")


def _prepara_influxdb(ix, args):
    try:
        n = ix.rows("SELECT count(*) AS n FROM pedidos")[0]["n"]
    except Exception:
        n = 0
    if n == 0:
        print("  AVISO: a base historico não tem pedidos (o boot não os carregou). Carregando agora;")
        print("         eles ficam na memória por até 1 h, e as consultas de 30 dias serão bem mais lentas.")
        p = pq.read_table(gen.path("pedidos")) if gen.path("pedidos").exists() else gen.pedidos()
        load.run(gen.lp_pedidos(p), ix.client, lambda c, b: ix.write(c, b), args.clients)
        with ix.client() as c:
            ix.write(c, gen.lp_clientes(gen.clientes()))


def run(args):
    ch, ix = ClickHouse(), InfluxDB(db=args.database or config.HISTORICO_DB)
    _prepara_clickhouse(ch, args)
    _prepara_influxdb(ix, args)
    res = Results("e09")
    chq, ixq = config.sqls("clickhouse/e09.sql"), config.sqls("influxdb/e09.sql")
    for nome, q in chq.items():
        print(f"  clickhouse {nome}...")
        with NodeSampler(config.CLICKHOUSE_NODE) as s:
            lat, err, rows = repete(lambda: ch.rows(q), args.reps, args.warmup)
        res.add("clickhouse", nome, linhas=len(rows or []), **resumo(lat), **s.summary(), erro=err or "")
    for nome, q in ixq.items():
        print(f"  influxdb {nome}...")
        with NodeSampler(config.INFLUXDB_NODE) as s:
            lat, err, rows = repete(lambda: ix.rows(q), args.reps, args.warmup)
        res.add("influxdb", nome, linhas=len(rows or []), **resumo(lat), **s.summary(), erro=(err or "")[:160])
    res.table(["linhas", "p50_ms", "p95_ms", "p99_ms", "cpu_avg_pct", "erro"])
    return res
