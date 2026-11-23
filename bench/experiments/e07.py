"""E7. Dashboard recente: 4 painéis atualizados por N usuários ao mesmo tempo, com dados chegando."""
import threading
import time

from .. import config
from ..dbs import ClickHouse, InfluxDB
from ..util import NodeSampler, Results, pct

REFRESH = 5.0  # cada usuário atualiza o dashboard a cada 5 s


def _usuarios(make_client, consultas, n, duracao):
    lat, erros = [], []
    t0 = time.perf_counter() + 1

    def usuario(i):
        with make_client() as c:
            k = 0
            while True:
                inicio = t0 + i * REFRESH / n + k * REFRESH  # usuários espalhados no ciclo
                if inicio - t0 >= duracao:
                    return
                if (d := inicio - time.perf_counter()) > 0:
                    time.sleep(d)
                for q in consultas:
                    a = time.perf_counter()
                    try:
                        q(c)
                        lat.append((time.perf_counter() - a) * 1000)
                    except Exception as e:
                        erros.append(str(e)[:160])
                k += 1

    th = [threading.Thread(target=usuario, args=(i,), daemon=True) for i in range(n)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    return lat, erros, time.perf_counter() - t0


def run(args):
    ch, ix = ClickHouse(), InfluxDB()
    res = Results("e07")
    chq, ixq = config.sqls("clickhouse/e07.sql"), config.sqls("influxdb/e07.sql")
    recentes = int(ch.exec("SELECT count() FROM telemetria WHERE time > now64(9) - INTERVAL 1 MINUTE").strip())
    if recentes == 0:
        print("  AVISO: nenhum ponto no último minuto. Deixe o `bench produce --rate 500` rodando em outro terminal.")
    alvos = {
        "clickhouse": (ch.client, [lambda c, q=q: ch.rows(q, c) for q in chq.values()], config.CLICKHOUSE_NODE),
        "influxdb": (ix.client, [lambda c, q=q: ix.rows(q, c) for q in ixq.values()], config.INFLUXDB_NODE),
    }
    for n in [int(x) for x in args.users.split(",")]:
        for db, (cli, qs, node) in alvos.items():
            print(f"  {db}: {n} usuários × {args.duration}s (4 painéis a cada {REFRESH:.0f} s)...")
            with NodeSampler(node) as s:
                lat, erros, wall = _usuarios(cli, qs, n, args.duration)
            if erros:
                print("   erros:", len(erros), erros[:2])
            p = pct(lat)
            res.add(db, f"{n} usuários", consultas_s=len(lat) / wall, p50_ms=p["p50"], p95_ms=p["p95"],
                    p99_ms=p["p99"], erros=len(erros), **s.summary())
            time.sleep(args.cooldown)
    res.table(["consultas_s", "p50_ms", "p95_ms", "p99_ms", "erros", "cpu_avg_pct", "cpu_max_pct"])
    return res
