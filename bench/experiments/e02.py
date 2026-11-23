"""E2. Escrita pequena e frequente: S sensores, um ponto por requisição, um por segundo.

Cada sensor é uma thread com a própria conexão HTTP. A latência é medida a partir do
instante *planejado* de envio (não do envio real), para não esconder atrasos quando o
banco segura a requisição (coordinated omission).
"""
import random
import threading
import time

from .. import config
from ..dbs import ClickHouse, InfluxDB
from ..util import NodeSampler, Results, pct

CH_VARIANTS = {
    "sync": {"async_insert": "0"},
    "async_wait": {"async_insert": "1", "wait_for_async_insert": "1"},
    "async_nowait": {"async_insert": "1", "wait_for_async_insert": "0"},
}
IX_VARIANTS = {"padrao": False, "no_sync": True}
MODELOS = ["A100", "B200", "C300", "D400", "E500"]


def _ts(ns):
    s, frac = divmod(ns, 1_000_000_000)
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(s)) + f".{frac:09d}"


def _point(i):
    return (f"dev-{i:05d}", f"site-{i % 10:02d}", MODELOS[(i // 10) % 5],
            round(random.uniform(18, 30), 2), round(random.uniform(40, 70), 1),
            round(random.uniform(0, 3), 3), round(random.uniform(20, 100), 1))


def _sensors(make_client, send, sensors, duration, warm=10):
    lat, ack, errs = [], [], []
    t0 = time.perf_counter() + 3.0  # folga para abrir as threads e conexões

    def sensor(i):
        offset = i / sensors  # espalha os sensores dentro de cada segundo
        with make_client() as c:
            for k in range(duration):
                planned = t0 + offset + k
                delay = planned - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
                sent = time.perf_counter()
                try:
                    send(c, i, time.time_ns())
                except Exception as e:
                    errs.append(str(e)[:200])
                else:
                    if k >= warm:  # descarta o aquecimento (abertura das conexões)
                        done = time.perf_counter()
                        lat.append((done - planned) * 1000)  # atraso em relação ao planejado
                        ack.append((done - sent) * 1000)     # confirmação: envio → resposta

    ths = [threading.Thread(target=sensor, args=(i,), daemon=True) for i in range(sensors)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    return lat, ack, errs, time.perf_counter() - t0


class _PartsSampler(threading.Thread):
    """Maior número de parts ativas numa partição da tabela, a cada 2 s."""

    def __init__(self, ch):
        super().__init__(daemon=True)
        self.ch, self.samples, self.stop = ch, [], threading.Event()

    def run(self):
        while not self.stop.wait(2):
            try:
                r = self.ch.rows("SELECT max(c) AS m FROM (SELECT partition, count() AS c FROM system.parts "
                                 "WHERE active AND database = currentDatabase() AND table = 'telemetria' "
                                 "GROUP BY partition)")
                self.samples.append(int(r[0]["m"] or 0))
            except Exception:
                pass


def ch_sender(ch, variant):
    settings = {"query": "INSERT INTO telemetria FORMAT JSONEachRow", **CH_VARIANTS[variant]}

    def send(c, i, ns):
        d, s, m, t, u, v, b = _point(i)
        body = (f'{{"time":"{_ts(ns)}","site":"{s}","modelo":"{m}","device_id":"{d}",'
                f'"temperatura":{t},"umidade":{u},"vibracao":{v},"bateria":{b}}}\n')
        r = c.post("", params=settings, content=body.encode())
        if r.status_code != 200:
            raise RuntimeError(r.text[:200])
    return send


def ix_sender(ix, variant):
    params = ix.write_params(IX_VARIANTS[variant])

    def send(c, i, ns):
        d, s, m, t, u, v, b = _point(i)
        line = (f"telemetria,device_id={d},modelo={m},site={s} "
                f"temperatura={t},umidade={u},vibracao={v},bateria={b} {ns}")
        r = c.post("/api/v3/write_lp", params=params, content=line.encode())
        if r.status_code not in (200, 204):
            raise RuntimeError(r.text[:200])
    return send


def run(args):
    ch, ix = ClickHouse(), InfluxDB()
    res = Results("e02")
    wanted = args.variants.split(",") if args.variants else None
    plan = [("clickhouse", v) for v in CH_VARIANTS] + [("influxdb", v) for v in IX_VARIANTS]
    for db, variant in plan:
        if wanted and variant not in wanted:
            continue
        print(f"  {db} {variant}: {args.sensors} sensores × {args.duration}s...")
        extra, sampler = {}, None
        if db == "clickhouse":
            ch.exec(config.sql("clickhouse/telemetria.sql"))
            sampler = _PartsSampler(ch)
            sampler.start()
            client, send, node = ch.client, ch_sender(ch, variant), config.CLICKHOUSE_NODE
        else:
            client, send, node = ix.client, ix_sender(ix, variant), config.INFLUXDB_NODE
        with NodeSampler(node) as s:
            lat, ack, errs, wall = _sensors(client, send, args.sensors, args.duration + args.warm_s, args.warm_s)
        if sampler:
            sampler.stop.set()
            sampler.join()
            if sampler.samples:
                extra = {"parts_particao_pico": max(sampler.samples), "parts_particao_fim": sampler.samples[-1]}
        if errs:
            print("   erros:", len(errs), errs[:2])
        p, a = pct(lat), pct(ack)
        res.add(db, variant, ok_s=len(lat) / max(wall - args.warm_s, 1), erros=len(errs),
                ack_p50_ms=a["p50"], ack_p99_ms=a["p99"], atraso_p50_ms=p["p50"], atraso_p99_ms=p["p99"],
                **extra, **s.summary())
        if args.cooldown:
            time.sleep(args.cooldown)
    res.table(["ok_s", "erros", "ack_p50_ms", "ack_p99_ms", "atraso_p50_ms", "atraso_p99_ms", "parts_particao_pico", "cpu_avg_pct"])
    return res
