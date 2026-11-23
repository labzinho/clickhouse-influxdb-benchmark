"""Percentis, coleta do node_exporter e gravação de resultados."""
import csv
import re
import threading
import time
from datetime import datetime, timezone

import httpx
import numpy as np

from . import config


def pct(values, ps=(50, 95, 99)) -> dict:
    if len(values) == 0:
        return {f"p{p}": float("nan") for p in ps}
    a = np.asarray(values, dtype=float)
    return {f"p{p}": float(np.percentile(a, p)) for p in ps}


# ---------------------------------------------------------------- node_exporter

_CPU = re.compile(r'^node_cpu_seconds_total\{cpu="(\d+)",mode="(\w+)"\} ([0-9.e+]+)$', re.M)
_MEM = re.compile(r'^node_memory_(MemTotal|MemAvailable)_bytes ([0-9.e+]+)$', re.M)


def _scrape(url):
    t = httpx.get(url, timeout=5).text
    busy = idle = 0.0
    for _, mode, v in _CPU.findall(t):
        if mode in ("idle", "iowait"):
            idle += float(v)
        else:
            busy += float(v)
    mem = {k: float(v) for k, v in _MEM.findall(t)}
    return busy, idle, mem.get("MemTotal", 0) - mem.get("MemAvailable", 0)


class NodeSampler:
    """Amostra CPU (%) e memória usada (GiB) da máquina do banco a cada `every` s."""

    def __init__(self, url, every=1.0):
        self.url, self.every = url, every
        self.cpu, self.mem = [], []
        self._stop = threading.Event()
        self._t = None

    def __enter__(self):
        if not self.url:
            return self
        try:
            _scrape(self.url)
        except Exception as e:  # sem node_exporter: segue sem coletar
            print(f"  (node_exporter indisponível em {self.url}: {e})")
            self.url = None
            return self
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def _run(self):
        prev = _scrape(self.url)
        while not self._stop.wait(self.every):
            try:
                cur = _scrape(self.url)
            except Exception:
                continue
            db, di = cur[0] - prev[0], cur[1] - prev[1]
            if db + di > 0:
                self.cpu.append(100 * db / (db + di))
            self.mem.append(cur[2] / 2**30)
            prev = cur

    def __exit__(self, *a):
        self._stop.set()
        if self._t:
            self._t.join()

    def summary(self) -> dict:
        if not self.cpu:
            return {}
        return {"cpu_avg_pct": float(np.mean(self.cpu)), "cpu_max_pct": float(np.max(self.cpu)),
                "mem_max_gib": float(np.max(self.mem))}


# ---------------------------------------------------------------- resultados

class Results:
    """Formato longo: experimento, banco, variação, métrica, valor."""

    def __init__(self, exp):
        self.exp = exp
        self.rows = []
        self.stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def add(self, db, variant, **metrics):
        for k, v in metrics.items():
            self.rows.append({"experimento": self.exp, "banco": db, "variacao": variant,
                              "metrica": k, "valor": v})

    def save(self):
        config.RESULTS.mkdir(parents=True, exist_ok=True)
        p = config.RESULTS / f"{self.exp}-{self.stamp}.csv"
        with open(p, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["experimento", "banco", "variacao", "metrica", "valor"])
            w.writeheader()
            w.writerows(self.rows)
        return p

    def table(self, metrics=None):
        """Imprime banco/variação nas linhas e métricas nas colunas."""
        keys, order = {}, []
        for r in self.rows:
            k = (r["banco"], r["variacao"])
            if k not in keys:
                keys[k] = {}
                order.append(k)
            keys[k][r["metrica"]] = r["valor"]
        metrics = metrics or list(dict.fromkeys(r["metrica"] for r in self.rows))
        head = ["banco", "variação"] + metrics
        lines = [head]
        for k in order:
            lines.append([k[0], k[1]] + [_fmt(keys[k].get(m, "")) for m in metrics])
        widths = [max(len(str(l[i])) for l in lines) for i in range(len(head))]
        for i, l in enumerate(lines):
            print("  " + "  ".join(str(c).rjust(w) if j > 1 and _num(c) else str(c).ljust(w)
                                   for j, (c, w) in enumerate(zip(l, widths))).rstrip())
            if i == 0:
                print("  " + "  ".join("-" * w for w in widths))


def _num(c):
    return bool(re.fullmatch(r"[-0-9 .—]+", str(c)))


def _fmt(v):
    if isinstance(v, float):
        if v != v:
            return "—"
        if v == int(v) and abs(v) < 1e15:
            return f"{int(v):,}".replace(",", " ")
        if abs(v) >= 1000:
            return f"{v:,.0f}".replace(",", " ")
        return f"{v:.2f}" if abs(v) >= 10 else f"{v:.3f}"
    return v


def now():
    return time.perf_counter()
