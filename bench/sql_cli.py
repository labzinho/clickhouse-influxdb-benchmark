"""bench sql clickhouse|influxdb "<consulta>": roda uma consulta e imprime uma tabela."""
from .dbs import ClickHouse, InfluxDB
from .util import _fmt, _num


def run(db, consulta, database=""):
    rows = ClickHouse().rows(consulta) if db == "clickhouse" else InfluxDB(db=database or None).rows(consulta)
    if not rows:
        print("(nenhuma linha)")
        return
    cols = list(dict.fromkeys(k for r in rows for k in r))
    tab = [cols] + [[_fmt(r.get(c, "")) if isinstance(r.get(c), float) else str(r.get(c, "")) for c in cols]
                    for r in rows]
    w = [max(len(str(l[i])) for l in tab) for i in range(len(cols))]
    for i, l in enumerate(tab):
        print("  " + "  ".join(c.rjust(w[j]) if i and _num(c) else c.ljust(w[j]) for j, c in enumerate(l)).rstrip())
        if i == 0:
            print("  " + "  ".join("-" * x for x in w))
    print(f"  ({len(rows)} linhas)")
