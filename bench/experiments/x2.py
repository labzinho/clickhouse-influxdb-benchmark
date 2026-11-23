"""X2. Formato aberto: os arquivos Parquet do InfluxDB lidos pelo DuckDB, sem o banco no meio.

Copia para o hub os arquivos de um dia da base `historico` (direto do volume, na execução local, ou pelo
agente da máquina do InfluxDB, na EC2), exporta o mesmo dia do ClickHouse em Parquet e faz a mesma
pergunta aos três: ao InfluxDB, ao DuckDB sobre os arquivos do InfluxDB e ao DuckDB sobre o export do ClickHouse.
"""
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import httpx

from .. import config
from ..dbs import ClickHouse, InfluxDB
from ..util import Results
from .comum import repete, resumo

PERGUNTA = "SELECT site, round(avg(temperatura), 3) AS temp_media, count(*) AS pontos FROM {fonte} GROUP BY site ORDER BY site"


def _copia_influx(ix, dia_ini, dia_fim, destino: Path):
    arquivos = ix.rows(f"SELECT path, size_bytes FROM system.parquet_files WHERE table_name = 'telemetria' "
                       f"AND min_time >= {dia_ini} AND max_time < {dia_fim} ORDER BY min_time")
    for i, a in enumerate(arquivos):
        alvo = destino / f"{i:04d}.parquet"
        if config.CONTROL == "docker":
            shutil.copyfile(Path(config.DADOS_INFLUX_LOCAL) / a["path"], alvo)
        else:
            with httpx.stream("GET", f"{config.AGENT_URL}/arquivo", params={"path": a["path"]}, timeout=60) as r:
                r.raise_for_status()
                with open(alvo, "wb") as f:
                    for bloco in r.iter_bytes():
                        f.write(bloco)
    return arquivos


def run(args):
    ix, ch = InfluxDB(db=args.database or config.HISTORICO_DB), ClickHouse()
    res = Results("x2")
    dia = (datetime.now(timezone.utc) - timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)
    ini, fim = int(dia.timestamp() * 1e9), int((dia + timedelta(days=1)).timestamp() * 1e9)
    lago = config.DATA / "lago"
    for sub in ("influxdb", "clickhouse"):
        shutil.rmtree(lago / sub, ignore_errors=True)
        (lago / sub).mkdir(parents=True)
    print(f"  dia escolhido: {dia:%Y-%m-%d}")

    # 1. a pergunta ao próprio InfluxDB
    q_ix = PERGUNTA.format(fonte=f"telemetria WHERE time >= to_timestamp_nanos({ini}) AND time < to_timestamp_nanos({fim})")
    lat, err, r_ix = repete(lambda: ix.rows(q_ix), args.reps, args.warmup)
    res.add("influxdb", "SQL no InfluxDB", linhas=sum(x["pontos"] for x in r_ix or []), **resumo(lat), erro=err or "")

    # 2. os arquivos do InfluxDB, copiados e lidos pelo DuckDB
    t0 = time.perf_counter()
    arqs = _copia_influx(ix, ini, fim, lago / "influxdb")
    copia = time.perf_counter() - t0
    con = duckdb.connect()
    fonte = f"read_parquet('{lago / 'influxdb'}/*.parquet')"
    lat, err, r_dk = repete(lambda: con.sql(PERGUNTA.format(fonte=fonte)).fetchall(), args.reps, args.warmup)
    res.add("duckdb", "Parquet do InfluxDB", arquivos=len(arqs), MiB=sum(a["size_bytes"] for a in arqs) / 2**20,
            linhas=sum(x[2] for x in r_dk or []), copia_s=copia, **resumo(lat), erro=err or "")
    print("  colunas no Parquet do InfluxDB:",
          ", ".join(f"{c[0]} {c[1]}" for c in con.sql(f"DESCRIBE SELECT * FROM {fonte}").fetchall()))

    # 3. o mesmo dia exportado do ClickHouse em Parquet
    t0 = time.perf_counter()
    alvo = lago / "clickhouse" / "dia.parquet"
    with ch.client() as c, c.stream("POST", "", params={"query": f"SELECT * FROM telemetria WHERE time >= "
                                    f"fromUnixTimestamp64Nano({ini}) AND time < fromUnixTimestamp64Nano({fim}) FORMAT Parquet"}) as r:
        r.raise_for_status()
        with open(alvo, "wb") as f:
            for bloco in r.iter_bytes():
                f.write(bloco)
    export = time.perf_counter() - t0
    fonte = f"read_parquet('{alvo}')"
    lat, err, r_ch = repete(lambda: con.sql(PERGUNTA.format(fonte=fonte)).fetchall(), args.reps, args.warmup)
    res.add("duckdb", "export do ClickHouse", arquivos=1, MiB=alvo.stat().st_size / 2**20,
            linhas=sum(x[2] for x in r_ch or []), copia_s=export, **resumo(lat), erro=err or "")

    res.table(["arquivos", "MiB", "linhas", "copia_s", "p50_ms", "p95_ms", "erro"])
    print(f"\n  arquivos em {lago}: abra com `duckdb` e explore (ex.: SELECT * FROM '{lago}/influxdb/*.parquet' LIMIT 5)")
    return res
