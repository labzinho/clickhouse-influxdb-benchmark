"""E4. Schema-on-write: chegou uma tag nova, um field novo, um tipo errado e um erro de digitação."""
import json
import re

import httpx

from .. import config
from ..dbs import ClickHouse, DBError, InfluxDB
from ..util import Results

TABELA = "telemetria_e4"  # nos dois bancos (no ClickHouse, com o mesmo DDL da ajustada)

NORMAL = [("dev-00001", 22.5), ("dev-00002", 23.1)]


def _lp(linhas):
    return "\n".join(linhas).encode()


def lotes(ns):
    """Os quatro lotes, em Line Protocol e em JSON (o mesmo conteúdo)."""
    lp = {
        "1. lote normal": [f"{TABELA},device_id={d},modelo=A100,site=site-01 temperatura={t} {ns + i}"
                           for i, (d, t) in enumerate(NORMAL)],
        "2. firmware novo (tag firmware, field pressao)": [
            f"{TABELA},device_id=dev-00003,firmware=2.1,modelo=A100,site=site-01 temperatura=22.8,pressao=1013.2 {ns + 10}",
            f"{TABELA},device_id=dev-00004,firmware=2.1,modelo=A100,site=site-01 temperatura=23.4,pressao=1012.7 {ns + 11}"],
        "3. um device manda temperatura=\"erro\"": [
            f"{TABELA},device_id=dev-00005,modelo=A100,site=site-01 temperatura=21.9 {ns + 20}",
            f"{TABELA},device_id=dev-00006,modelo=A100,site=site-01 temperatura=\"erro\" {ns + 21}",
            f"{TABELA},device_id=dev-00007,modelo=A100,site=site-01 temperatura=22.2 {ns + 22}"],
        "4. erro de digitação (temperatrua)": [
            f"{TABELA},device_id=dev-00008,modelo=A100,site=site-01 temperatrua=22.6 {ns + 30}"],
    }
    from .e02 import _ts
    js = {}
    for nome, linhas in lp.items():
        rows = []
        for l in linhas:
            serie, campos, t = l.split(" ")
            tags = dict(kv.split("=") for kv in serie.split(",")[1:])
            row = {"time": _ts(int(t)), **tags}
            for kv in campos.split(","):
                k, v = kv.split("=")
                row[k] = v.strip('"') if v.startswith('"') else float(v)
            rows.append(row)
        js[nome] = "\n".join(json.dumps(r) for r in rows).encode()
    return {k: _lp(v) for k, v in lp.items()}, js


def run(args):
    import time
    ns = time.time_ns()
    lp, js = lotes(ns)
    res = Results("e04")

    # ---------------- InfluxDB
    ix = InfluxDB()
    with ix.client() as c:
        c.delete("/api/v3/configure/table", params={"db": ix.db, "table": TABELA})  # recomeça do zero
        for nome, corpo in lp.items():
            r = c.post("/api/v3/write_lp", params=ix.write_params(), content=corpo)
            antes = len(corpo.splitlines())
            if r.status_code in (200, 204):
                res.add("influxdb", nome, resultado="aceito", linhas_enviadas=antes, detalhe="")
            else:
                erros = r.json().get("data", [])
                res.add("influxdb", nome, resultado="parcial" if erros else "recusado", linhas_enviadas=antes,
                        detalhe="; ".join(f"linha {e['line_number']}: " + e["error_message"].replace("iox::column_type::field::", "")
                                          for e in erros)[:110])
        cols = [r["column_name"] for r in ix.rows(
            f"SELECT column_name FROM information_schema.columns WHERE table_name = '{TABELA}' ORDER BY column_name", c)]
        n = ix.rows(f"SELECT count(*) AS n, count(pressao) AS p FROM {TABELA}", c)[0]
    res.add("influxdb", "→ resultado final", resultado=f"{n['n']} linhas, {n['p']} com pressao",
            linhas_enviadas=8, detalhe="colunas: " + ", ".join(cols))

    # ---------------- ClickHouse
    ch = ClickHouse()
    ch.exec(f"DROP TABLE IF EXISTS {TABELA} SYNC")
    ch.exec(config.sql("clickhouse/telemetria.sql").replace("telemetria (", f"{TABELA} (", 1))

    def tenta(nome, corpo, **settings):
        with ch.client() as c:
            try:
                ch.insert(c, TABELA, corpo, "JSONEachRow", **settings)
                return "aceito", ""
            except DBError as e:
                msg = " ".join(str(e).split("(at row")[0].split())
                msg = re.sub(r"^Code: \d+\. DB::Exception: ", "", msg).split(' {"')[0].split(" (while reading")[0]
                return "recusado", msg[:110]

    def linhas():
        return int(ch.exec(f"SELECT count() FROM {TABELA}").strip())

    for nome, corpo in js.items():
        antes = linhas()
        r, det = tenta(nome, corpo)
        if not det:
            det = f"gravadas: {linhas() - antes}"
            if nome.startswith("4."):
                t = ch.exec(f"SELECT temperatura FROM {TABELA} WHERE device_id = 'dev-00008'").strip()
                det += f"; temperatura gravada = {t} (valor padrão do tipo)"
        res.add("clickhouse", nome, resultado=r, linhas_enviadas=len(corpo.splitlines()), detalhe=det)
    r, det = tenta("2b", js["2. firmware novo (tag firmware, field pressao)"], input_format_skip_unknown_fields="0")
    res.add("clickhouse", "2b. o mesmo lote com skip_unknown_fields=0", resultado=r, linhas_enviadas=2, detalhe=det)
    cols = [r["name"] for r in ch.rows(f"SELECT name FROM system.columns WHERE table = '{TABELA}' "
                                        "AND database = currentDatabase() ORDER BY name")]
    res.add("clickhouse", "→ resultado final", resultado=f"{linhas()} linhas, 0 com pressao", linhas_enviadas=8,
            detalhe="colunas: " + ", ".join(cols))

    # a correção: o modelador acrescenta as colunas, e o lote do firmware novo passa a gravar tudo
    ch.exec(f"ALTER TABLE {TABELA} ADD COLUMN firmware LowCardinality(Nullable(String)), "
            "ADD COLUMN pressao Nullable(Float64)")
    r, det = tenta("2c", js["2. firmware novo (tag firmware, field pressao)"])
    p = ch.exec(f"SELECT count(pressao) FROM {TABELA}").strip()
    res.add("clickhouse", "5. depois do ALTER TABLE ADD COLUMN", resultado=r, linhas_enviadas=2,
            detalhe=f"linhas com pressao: {p}")

    res.table(["resultado", "linhas_enviadas", "detalhe"])
    return res
