"""E1. Carga histórica em lote + disco e compressão (ingênuo × ajustado × InfluxDB)."""
import time

from .. import config, gen, load
from ..dbs import ClickHouse, InfluxDB
from ..util import NodeSampler, Results

TABLES = ("telemetria_ingenua", "telemetria_gorilla", "telemetria")


def ch_parts(ch, table):
    r = ch.rows(f"""SELECT count() AS parts, sum(rows) AS linhas,
                    sum(data_compressed_bytes) AS comprimido, sum(data_uncompressed_bytes) AS bruto,
                    sum(bytes_on_disk) AS disco
                    FROM system.parts WHERE active AND database = currentDatabase() AND table = '{table}'""")[0]
    return {k: int(v) for k, v in r.items()}


def influx_files(ix, table="telemetria"):
    try:
        r = ix.rows(f"SELECT count(*) AS arquivos, sum(size_bytes) AS bytes, sum(row_count) AS linhas "
                    f"FROM system.parquet_files WHERE table_name = '{table}'")
        r = r[0] if r else {}
    except Exception as e:
        print(f"  (system.parquet_files: {e})")
        r = {}
    return {k: int(r.get(k) or 0) for k in ("arquivos", "bytes", "linhas")}


def run(args):
    t = gen.read()
    if args.rows:
        t = t.slice(0, args.rows)
    n = t.num_rows
    ch, ix = ClickHouse(), InfluxDB()
    res = Results("e01")
    print(f"  {n:,} linhas, lotes de {args.batch:,}, {args.clients} clientes".replace(",", "."))

    arrow = gen.arrow_batches(t, args.batch)
    for table in TABLES:
        ch.exec(f"DROP TABLE IF EXISTS {table} SYNC")
        ch.exec(config.sql(f"clickhouse/{table}.sql"))
        print(f"  ClickHouse {table}: carregando...")
        with NodeSampler(config.CLICKHOUSE_NODE) as s:
            r = load.run(arrow, ch.client, lambda c, b, tb=table: ch.insert(c, tb, b), args.clients)
        if r["_errors"]:
            print("   erros:", r["_errors"])
        p0 = ch_parts(ch, table)
        res.add("clickhouse", table, pontos_s=n / r["segundos"], segundos=r["segundos"],
                lote_p50_ms=r["lote_p50_ms"], lote_p99_ms=r["lote_p99_ms"], erros=r["erros"],
                parts_apos_carga=p0["parts"], **s.summary())
    del arrow

    lp = gen.lp_batches(t, args.batch)
    print("  InfluxDB: carregando...")
    with NodeSampler(config.INFLUXDB_NODE) as s:
        r = load.run(lp, ix.client, lambda c, b: ix.write(c, b), args.clients)
    if r["_errors"]:
        print("   erros:", r["_errors"])
    res.add("influxdb", "telemetria", pontos_s=n / r["segundos"], segundos=r["segundos"],
            lote_p50_ms=r["lote_p50_ms"], lote_p99_ms=r["lote_p99_ms"], erros=r["erros"], **s.summary())
    del lp

    # espera os merges do ClickHouse assentarem e olha a persistência do InfluxDB
    print(f"  aguardando {args.settle}s (merges no ClickHouse, snapshot no InfluxDB)...")
    start = time.time()
    while time.time() - start < args.settle:
        if time.time() - start > 10 and int(ch.exec("SELECT count() FROM system.merges").strip()) == 0:
            break
        time.sleep(2)
    for table in TABLES:
        p = ch_parts(ch, table)
        res.add("clickhouse", table, parts=p["parts"], linhas=p["linhas"], MiB_disco=p["disco"] / 2**20,
                bytes_por_ponto=p["disco"] / max(p["linhas"], 1), taxa_compressao=p["bruto"] / max(p["comprimido"], 1))
    f = influx_files(ix)
    cnt = ix.rows("SELECT count(*) AS n FROM telemetria")[0]["n"]
    res.add("influxdb", "telemetria", parquet_arquivos=f["arquivos"], linhas=int(cnt),
            linhas_em_parquet=f["linhas"], MiB_disco=f["bytes"] / 2**20,
            bytes_por_ponto=(f["bytes"] / f["linhas"]) if f["linhas"] else float("nan"))
    res.table(["pontos_s", "segundos", "lote_p50_ms", "lote_p99_ms", "erros", "cpu_avg_pct", "mem_max_gib"])
    print()
    res.table(["linhas", "parts", "parquet_arquivos", "MiB_disco", "bytes_por_ponto", "taxa_compressao"])
    return res
