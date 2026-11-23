"""bench produce: produtor contínuo. A cada segundo, o mesmo lote vai para os dois bancos."""
import json
import random
import threading
import time

from . import config
from .dbs import ClickHouse, InfluxDB
from .experiments.e02 import MODELOS, _ts


def _lote(rate, devices, ns):
    linhas = []
    for k in range(rate):
        i = k % devices
        t = ns + k * 1000  # timestamps distintos dentro do segundo
        linhas.append((f"dev-{i:05d}", f"site-{i % 10:02d}", MODELOS[(i // 10) % 5], t,
                       round(random.gauss(24 + 0.5 * (i % 10), 1.5), 2), round(random.uniform(40, 70), 1),
                       round(random.gammavariate(2, 0.5), 3), round(random.uniform(20, 100), 1)))
    return linhas


def run(rate=500, devices=500, duration=0):
    ch, ix = ClickHouse(), InfluxDB()
    ch.exec(config.sql("clickhouse/telemetria.sql"))  # a tabela ajustada (o InfluxDB cria a dele sozinho)
    stats = {"clickhouse": [0, 0], "influxdb": [0, 0]}  # pontos ok, erros
    print(f"  produzindo {rate} pontos/s em {devices} devices nos dois bancos (Ctrl+C para parar)")

    def envia(nome, cliente, corpo, send):
        try:
            send(cliente, corpo)
            stats[nome][0] += rate
        except Exception as e:
            stats[nome][1] += 1
            print(f"  {nome}: {str(e)[:160]}")

    t0 = time.time()
    with ch.client() as cc, ix.client() as ic:
        k = 0
        try:
            while not duration or time.time() - t0 < duration:
                alvo = t0 + k
                if (d := alvo - time.time()) > 0:
                    time.sleep(d)
                pts = _lote(rate, devices, time.time_ns())
                lp = "\n".join(f"telemetria,device_id={p[0]},modelo={p[2]},site={p[1]} temperatura={p[4]},"
                               f"umidade={p[5]},vibracao={p[6]},bateria={p[7]} {p[3]}" for p in pts).encode()
                js = "\n".join(json.dumps({"time": _ts(p[3]), "site": p[1], "modelo": p[2], "device_id": p[0],
                                           "temperatura": p[4], "umidade": p[5], "vibracao": p[6],
                                           "bateria": p[7]}) for p in pts).encode()
                th = [threading.Thread(target=envia, args=("clickhouse", cc, js,
                                                           lambda c, b: ch.insert(c, "telemetria", b, "JSONEachRow"))),
                      threading.Thread(target=envia, args=("influxdb", ic, lp, lambda c, b: ix.write(c, b)))]
                for t in th:
                    t.start()
                for t in th:
                    t.join()
                k += 1
                if k % 10 == 0:
                    print(f"  {k:5d} s · clickhouse {stats['clickhouse'][0]:,} pontos · "
                          f"influxdb {stats['influxdb'][0]:,} pontos".replace(",", " "), flush=True)
        except KeyboardInterrupt:
            pass
    print(f"  fim: {stats}")
