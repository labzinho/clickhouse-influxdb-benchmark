"""E6. Último valor de cada série: Last Value Cache × consulta × materialized view."""
from .. import config, gen, load
from ..dbs import ClickHouse, InfluxDB
from ..util import Results
from .comum import jsonl, lp, pontos, repete, resumo

DEVICES = 500
MV = """
CREATE TABLE IF NOT EXISTS estado_atual (
  device_id String, time DateTime64(9), temperatura Float64, umidade Float64, vibracao Float64, bateria Float64
) ENGINE = ReplacingMergeTree(time) ORDER BY device_id;
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_estado_atual TO estado_atual AS
SELECT device_id, time, temperatura, umidade, vibracao, bateria FROM telemetria
"""


def run(args):
    ch, ix = ClickHouse(), InfluxDB()
    res = Results("e06")
    ch.exec(config.sql("clickhouse/telemetria.sql"))
    for stmt in MV.split(";"):
        ch.exec(stmt)
    with ix.client() as c:
        r = c.post("/api/v3/configure/last_cache", json={
            "db": ix.db, "table": "telemetria", "name": "lvc_e6", "key_columns": ["device_id"],
            "value_columns": ["temperatura", "umidade", "vibracao", "bateria"], "count": 1, "ttl": 3600})
        if r.status_code not in (200, 201, 409):
            print("  last_cache:", r.status_code, r.text[:200])

    # o cache e a materialized view só enxergam escritas novas. A "última hora" de um sistema ao vivo:
    # os 500 sensores passam a reportar a cada segundo (1,8 milhão de pontos), nos dois bancos
    t = gen.telemetria(devices=DEVICES, step_s=1, span_s=3600, seed=11)
    print(f"  carregando a última hora: {t.num_rows:,} pontos em cada banco...".replace(",", " "))
    load.run(gen.arrow_batches(t), ch.client, lambda c, b: ch.insert(c, "telemetria", b), args.clients)
    load.run(gen.lp_batches(t), ix.client, lambda c, b: ix.write(c, b), args.clients)
    with ch.client() as cc, ix.client() as ic:  # e uma leitura "agora" de cada sensor
        pts = pontos(DEVICES)
        ch.insert(cc, "telemetria", jsonl(pts), "JSONEachRow")
        ix.write(ic, lp(pts))

    ch_q, ix_q = config.sqls("clickhouse/e06.sql"), config.sqls("influxdb/e06.sql")
    alvos = [("influxdb", "sem_cache", lambda: ix.rows(ix_q["sem_cache"])),
             ("influxdb", "last_value_cache", lambda: ix.rows(ix_q["last_value_cache"])),
             ("clickhouse", "argmax", lambda: ch.rows(ch_q["argmax"])),
             ("clickhouse", "mv_estado_atual", lambda: ch.rows(ch_q["mv_estado_atual"]))]
    for db, nome, fn in alvos:
        print(f"  {db} {nome}...")
        lat, err, rows = repete(fn, args.reps, args.warmup)
        res.add(db, nome, sensores=len(rows or []), **resumo(lat), erro=err or "")
    res.table(["sensores", "p50_ms", "p95_ms", "p99_ms", "erro"])
    return res
