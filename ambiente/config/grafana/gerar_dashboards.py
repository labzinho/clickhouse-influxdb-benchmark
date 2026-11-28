"""Gera os dashboards do Grafana. Rode de novo depois de mudar sql/*/e07.sql:
   python3 ambiente/config/grafana/gerar_dashboards.py
"""
import json
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ))
from bench import config  # noqa: E402

OUT = RAIZ / "ambiente/config/grafana/dashboards"
PROM = {"type": "prometheus", "uid": "prometheus"}
CH = {"type": "grafana-clickhouse-datasource", "uid": "clickhouse"}
IX = {"type": "influxdb", "uid": "influxdb"}


def painel(pid, titulo, x, y, w, h, ds, alvos, tipo="timeseries", unidade=None, extra=None):
    p = {"id": pid, "type": tipo, "title": titulo, "datasource": ds, "gridPos": {"x": x, "y": y, "w": w, "h": h},
         "targets": alvos, "fieldConfig": {"defaults": {}, "overrides": []}, "options": {}}
    if unidade:
        p["fieldConfig"]["defaults"]["unit"] = unidade
    p.update(extra or {})
    return p


def dash(uid, titulo, paineis, refresh="5s", janela="now-15m"):
    return {"uid": uid, "title": titulo, "schemaVersion": 39, "refresh": refresh, "editable": True,
            "time": {"from": janela, "to": "now"}, "panels": paineis, "tags": ["laboratorio"]}


def recursos():
    q = lambda expr, leg="{{maquina}}": [{"refId": "A", "datasource": PROM, "expr": expr, "legendFormat": leg}]
    return dash("recursos", "Recursos (máquinas dos bancos)", [
        painel(1, "CPU (%)", 0, 0, 12, 9, PROM, q(
            '100 * (1 - sum by (maquina) (rate(node_cpu_seconds_total{mode=~"idle|iowait"}[30s])) '
            '/ sum by (maquina) (rate(node_cpu_seconds_total[30s])))'), unidade="percent",
            extra={"fieldConfig": {"defaults": {"unit": "percent", "min": 0, "max": 100}, "overrides": []}}),
        painel(2, "Memória usada", 12, 0, 12, 9, PROM, q(
            "node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes"), unidade="bytes"),
        painel(3, "Escrita em disco", 0, 9, 12, 9, PROM, q(
            "sum by (maquina) (rate(node_disk_written_bytes_total[30s]))"), unidade="Bps"),
        painel(4, "Disco usado (/)", 12, 9, 12, 9, PROM, q(
            'node_filesystem_size_bytes{mountpoint="/"} - node_filesystem_avail_bytes{mountpoint="/"}'),
            unidade="bytes"),
    ], refresh="5s", janela="now-30m")


def sala():
    chq, ixq = config.sqls("clickhouse/e07.sql"), config.sqls("influxdb/e07.sql")
    titulos = {"media_por_site_10s": ("Temperatura média por site (10 s)", "timeseries"),
               "vibracao_max_por_modelo": ("Vibração máxima por modelo (1 h)", "barchart"),
               "pontos_por_minuto": ("Pontos por minuto (1 h)", "timeseries"),
               "top10_mais_quentes": ("Os 10 sensores mais quentes (15 min)", "table")}
    paineis, pid = [], 1
    for y, (nome, (titulo, tipo)) in enumerate(titulos.items()):
        serie = tipo == "timeseries"
        ch_alvo = [{"refId": "A", "datasource": CH, "editorType": "sql", "rawSql": chq[nome],
                    "format": 0 if serie else 1, "queryType": "timeseries" if serie else "table"}]
        ix_alvo = [{"refId": "A", "datasource": IX, "rawSql": ixq[nome], "rawQuery": True,
                    "format": "time_series" if serie else "table"}]
        extra = {"options": {"xField": "modelo"}} if tipo == "barchart" else None
        paineis.append(painel(pid, f"ClickHouse · {titulo}", 0, y * 8, 12, 8, CH, ch_alvo, tipo, extra=extra))
        paineis.append(painel(pid + 1, f"InfluxDB · {titulo}", 12, y * 8, 12, 8, IX, ix_alvo, tipo, extra=extra))
        pid += 2
    return dash("sala-de-controle", "Sala de controle (E7): os dois bancos lado a lado", paineis)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for nome, d in (("recursos", recursos()), ("sala-de-controle", sala())):
        (OUT / f"{nome}.json").write_text(json.dumps(d, indent=2, ensure_ascii=False))
        print("ok", nome)
