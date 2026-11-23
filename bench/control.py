"""bench reset / bench restart: devolve um banco ao estado inicial ou reinicia o InfluxDB com flags."""
import shlex
import subprocess
import time
from pathlib import Path

import httpx

from . import config
from .dbs import ClickHouse, InfluxDB


def reset(db: str):
    if db == "clickhouse":
        ch = ClickHouse()
        for r in ch.rows("SELECT name, engine FROM system.tables WHERE database = currentDatabase() "
                         "ORDER BY engine = 'MaterializedView' DESC"):
            kind = "DICTIONARY" if r["engine"] == "Dictionary" else "TABLE"
            ch.exec(f"DROP {kind} IF EXISTS `{r['name']}` SYNC")
            print(f"  clickhouse: {r['name']} apagada")
        for r in ch.rows("SELECT name FROM system.dictionaries WHERE database = currentDatabase()"):
            ch.exec(f"DROP DICTIONARY IF EXISTS `{r['name']}`")
    elif db == "influxdb":
        ix = InfluxDB()
        with ix.client() as c:
            for r in ix.rows("SELECT database_name FROM system.databases WHERE NOT deleted", c, db="_internal"):
                nome = r["database_name"]
                if nome in ("_internal", config.HISTORICO_DB):
                    continue
                c.delete("/api/v3/configure/database", params={"db": nome}).raise_for_status()
                print(f"  influxdb: base {nome} apagada")
        print(f"  (a base {config.HISTORICO_DB}, carregada no boot, foi mantida)")
    else:
        raise SystemExit("uso: bench reset clickhouse|influxdb")


def restart_influxdb(args: list[str]):
    texto = shlex.join(args)
    t0 = time.time()
    if config.CONTROL == "docker":
        Path(config.CONTROLE_DIR, "influxdb.args").write_text(texto)
        subprocess.run(["docker", "restart", config.INFLUXDB_CONTAINER], check=True, capture_output=True)
        ix = InfluxDB()
        while True:
            try:
                ix.version()
                break
            except Exception:
                time.sleep(1)
        print(f"  influxdb reiniciado com: {texto or '(configuração padrão)'} ({time.time() - t0:.1f} s)")
    else:
        r = httpx.post(f"{config.AGENT_URL}/restart", json={"args": texto}, timeout=180)
        if r.status_code != 200:
            raise SystemExit(f"  erro do agente: {r.text}")
        d = r.json()
        print(f"  influxdb reiniciado com: {d['args'] or '(configuração padrão)'} ({d['segundos']} s)")
