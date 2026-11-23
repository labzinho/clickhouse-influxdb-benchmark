"""E2x. Escrita granular ampliada: sensor fechado × aberto, escala e CPU por container.

Experimental (protótipo). Reaproveita os senders e variações do E2 e acrescenta:
- E2_MODO=fechado (padrão): cada sensor espera a confirmação antes de mandar o próximo
  ponto, como um cliente HTTP síncrono; uma confirmação lenta atrasa os envios seguintes.
- E2_MODO=aberto: cada sensor dispara no horário, sem esperar a confirmação anterior
  (como um agente com buffer).
- E2_PROCS=N: divide os sensores em N processos (para o cliente aguentar milhares).
- E2_CPU_CLICKHOUSE / E2_CPU_INFLUXDB=<container>: mede a CPU do banco pelo cgroup do
  container (em % dos vCPUs do cpuset dele), em vez do node_exporter da máquina.

Latências: confirmação (envio → resposta), atraso (planejado → resposta, inclui a fila) e,
no modo aberto, o atraso do próprio cliente para enviar (planejado → envio): se ele crescer,
o gargalo é o gerador, não o banco.
"""
import heapq
import multiprocessing as mp
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .. import config
from ..dbs import ClickHouse, InfluxDB
from ..util import NodeSampler, Results, pct
from .e02 import CH_VARIANTS, IX_VARIANTS, _PartsSampler, ch_sender, ix_sender

MODO = os.environ.get("E2_MODO", "fechado")
PROCS = int(os.environ.get("E2_PROCS", "1"))
CPU_CONTAINER = {"clickhouse": os.environ.get("E2_CPU_CLICKHOUSE", ""),
                 "influxdb": os.environ.get("E2_CPU_INFLUXDB", "")}


def _make(db, variant):
    if db == "clickhouse":
        ch = ClickHouse()
        return ch.client, ch_sender(ch, variant)
    ix = InfluxDB()
    return ix.client, ix_sender(ix, variant)


def _worker(job):
    """Roda os sensores [lo, hi) de um total de `sensors`. Devolve as latências (ms) e os erros."""
    db, variant, lo, hi, sensors, duration, warm, modo, t0_wall = job
    make_client, send = _make(db, variant)
    t0 = t0_wall + (time.perf_counter() - time.time())  # relógio de parede → perf_counter
    lat, ack, lag, errs = [], [], [], []
    lock = threading.Lock()

    def one(c, i, k, planned):
        sent = time.perf_counter()
        try:
            send(c, i, time.time_ns())
        except Exception as e:
            with lock:
                errs.append(str(e)[:200])
            return
        done = time.perf_counter()
        if k >= warm:
            with lock:
                lat.append((done - planned) * 1000)
                ack.append((done - sent) * 1000)
                lag.append((sent - planned) * 1000)

    def sleep_until(t):
        d = t - time.perf_counter()
        if d > 0:
            time.sleep(d)

    if modo == "fechado":
        def sensor(i):
            with make_client() as c:
                for k in range(duration):
                    planned = t0 + i / sensors + k
                    sleep_until(planned)
                    one(c, i, k, planned)
        ths = [threading.Thread(target=sensor, args=(i,), daemon=True) for i in range(lo, hi)]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
    else:
        local, clients = threading.local(), []

        def task(i, k, planned):
            c = getattr(local, "c", None)
            if c is None:
                c = local.c = make_client()
                with lock:
                    clients.append(c)
            one(c, i, k, planned)

        agenda = [(t0 + i / sensors, i, 0) for i in range(lo, hi)]
        heapq.heapify(agenda)
        with ThreadPoolExecutor(max_workers=3 * (hi - lo) + 16) as ex:
            while agenda:
                planned, i, k = heapq.heappop(agenda)
                sleep_until(planned)
                ex.submit(task, i, k, planned)
                if k + 1 < duration:
                    heapq.heappush(agenda, (planned + 1.0, i, k + 1))
        for c in clients:
            c.close()
    return lat, ack, lag, errs


class CgroupSampler:
    """CPU (% dos vCPUs do cpuset) e memória (GiB) de um container, lidas do cgroup v2."""

    def __init__(self, container, every=1.0):
        out = subprocess.run(["docker", "inspect", "-f", "{{.Id}} {{.HostConfig.CpusetCpus}}", container],
                             capture_output=True, text=True, check=True).stdout.split()
        cid, cpuset = out[0], (out[1] if len(out) > 1 else "")
        self.dir = f"/sys/fs/cgroup/system.slice/docker-{cid}.scope"
        self.ncpu = _count_cpus(cpuset) or os.cpu_count()
        self.every, self.cpu, self.mem = every, [], []
        self._stop, self._t = threading.Event(), None

    def _usage(self):
        with open(f"{self.dir}/cpu.stat") as f:
            return int(f.readline().split()[1]) / 1e6  # usage_usec → s

    def _run(self):
        prev, tp = self._usage(), time.perf_counter()
        while not self._stop.wait(self.every):
            cur, tc = self._usage(), time.perf_counter()
            self.cpu.append(100 * (cur - prev) / (tc - tp) / self.ncpu)
            with open(f"{self.dir}/memory.current") as f:
                self.mem.append(int(f.read()) / 2**30)
            prev, tp = cur, tc

    def __enter__(self):
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def __exit__(self, *a):
        self._stop.set()
        self._t.join()

    def summary(self):
        if not self.cpu:
            return {}
        return {"cpu_avg_pct": float(np.mean(self.cpu)), "cpu_max_pct": float(np.max(self.cpu)),
                "mem_max_gib": float(np.max(self.mem))}


def _count_cpus(cpuset):
    n = 0
    for part in filter(None, cpuset.split(",")):
        a, _, b = part.partition("-")
        n += int(b or a) - int(a) + 1
    return n


def run(args):
    ch = ClickHouse()
    res = Results("e02x")
    wanted = args.variants.split(",") if args.variants else None
    plan = [("clickhouse", v) for v in CH_VARIANTS] + [("influxdb", v) for v in IX_VARIANTS]
    procs = max(1, min(PROCS, args.sensors))
    total = args.duration + args.warm_s
    for db, variant in plan:
        if wanted and variant not in wanted:
            continue
        name = f"{variant}{'/' + args.label if args.label else ''} {MODO} {args.sensors}"
        print(f"  {db} {name}: {procs} proc. × {args.duration}s...", flush=True)
        extra, sampler = {}, None
        if db == "clickhouse":
            ch.exec(config.sql("clickhouse/telemetria.sql"))
            sampler = _PartsSampler(ch)
            sampler.start()
        t0_wall = time.time() + 3.0
        cuts = [round(j * args.sensors / procs) for j in range(procs + 1)]
        jobs = [(db, variant, cuts[j], cuts[j + 1], args.sensors, total, args.warm_s, MODO, t0_wall)
                for j in range(procs)]
        cpu = CgroupSampler(CPU_CONTAINER[db]) if CPU_CONTAINER[db] else NodeSampler(
            config.CLICKHOUSE_NODE if db == "clickhouse" else config.INFLUXDB_NODE)
        with cpu as s:
            if procs == 1:
                parts = [_worker(jobs[0])]
            else:
                with mp.get_context("fork").Pool(procs) as pool:
                    parts = pool.map(_worker, jobs)
        wall = time.time() - t0_wall
        lat, ack, lag, errs = ([x for p in parts for x in p[j]] for j in range(4))
        if sampler:
            sampler.stop.set()
            sampler.join()
            if sampler.samples:
                extra = {"parts_particao_pico": max(sampler.samples), "parts_particao_fim": sampler.samples[-1]}
        if errs:
            print("   erros:", len(errs), errs[:2], flush=True)
        p, a, g = pct(lat), pct(ack), pct(lag)
        if MODO == "aberto":
            extra["cliente_atraso_p99_ms"] = g["p99"]
        res.add(db, name, ok_s=len(lat) / max(wall - args.warm_s, 1), erros=len(errs),
                ack_p50_ms=a["p50"], ack_p99_ms=a["p99"], atraso_p50_ms=p["p50"], atraso_p99_ms=p["p99"],
                **extra, **s.summary())
        if args.cooldown:
            time.sleep(args.cooldown)
    res.table(["ok_s", "erros", "ack_p50_ms", "ack_p99_ms", "atraso_p50_ms", "atraso_p99_ms",
               "cliente_atraso_p99_ms", "parts_particao_pico", "cpu_avg_pct", "mem_max_gib"])
    return res
