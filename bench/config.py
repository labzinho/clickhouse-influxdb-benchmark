"""Endereços dos bancos e caminhos do harness (lidos do ambiente)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("BENCH_DATA", ROOT / "data"))
RESULTS = Path(os.environ.get("BENCH_RESULTS", ROOT / "results"))
SQL = ROOT / "sql"

CLICKHOUSE_HOST = os.environ.get("CLICKHOUSE_HOST", "localhost")
CLICKHOUSE_PORT = int(os.environ.get("CLICKHOUSE_PORT", "8123"))
CLICKHOUSE_USER = os.environ.get("CLICKHOUSE_USER", "default")
CLICKHOUSE_PASSWORD = os.environ.get("CLICKHOUSE_PASSWORD", "bench")

INFLUXDB_HOST = os.environ.get("INFLUXDB_HOST", "localhost")
INFLUXDB_PORT = int(os.environ.get("INFLUXDB_PORT", "8181"))
INFLUXDB_DB = os.environ.get("INFLUXDB_DB", "bench")

# node_exporter em cada máquina de banco (porta 9100). Vazio = não coleta.
CLICKHOUSE_NODE = os.environ.get("CLICKHOUSE_NODE", f"http://{CLICKHOUSE_HOST}:9100/metrics")
INFLUXDB_NODE = os.environ.get("INFLUXDB_NODE", f"http://{INFLUXDB_HOST}:9100/metrics")

# endpoint nulo para a calibração (E0)
NULL_URL = os.environ.get("NULL_URL", "http://localhost:8099/")


def sql(path: str, **fmt) -> str:
    text = (SQL / path).read_text()
    lines = [l for l in text.splitlines() if not l.strip().startswith("--")]
    return "\n".join(lines).format(**fmt).strip().rstrip(";")

# Controle do servidor do InfluxDB (bench restart):
#   agent  → agente HTTP na máquina do InfluxDB (EC2)
#   docker → o próprio hub grava as flags e reinicia o container (execução local, com o socket do Docker)
CONTROL = os.environ.get("BENCH_CONTROL", "agent")
AGENT_URL = os.environ.get("INFLUXDB_AGENT", f"http://{INFLUXDB_HOST}:7000")
CONTROLE_DIR = os.environ.get("CONTROLE", "/controle")
INFLUXDB_CONTAINER = os.environ.get("INFLUXDB_CONTAINER", "influxdb")
HISTORICO_DB = os.environ.get("HISTORICO_DB", "historico")


def sqls(path: str, **fmt) -> dict[str, str]:
    """Arquivo com várias consultas, cada uma precedida de uma linha `-- nome: <nome>`."""
    out, nome, buf = {}, None, []
    for l in (SQL / path).read_text().splitlines():
        if l.strip().startswith("-- nome:"):
            if nome:
                out[nome] = "\n".join(buf).format(**fmt).strip().rstrip(";")
            nome, buf = l.split(":", 1)[1].strip(), []
        elif not l.strip().startswith("--"):
            buf.append(l)
    if nome:
        out[nome] = "\n".join(buf).format(**fmt).strip().rstrip(";")
    return out
CLICKHOUSE_AGENT = os.environ.get("CLICKHOUSE_AGENT", f"http://{CLICKHOUSE_HOST}:7000")
# execução local: o hub lê os arquivos do InfluxDB direto do volume (montado só para leitura)
DADOS_INFLUX_LOCAL = os.environ.get("DADOS_INFLUX_LOCAL", "/influxdb-dados/data")
