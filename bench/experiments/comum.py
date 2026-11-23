"""Pedaços comuns aos experimentos: repetição de consultas e uma "batida" de pontos atuais."""
import json
import random
import time

from ..util import now, pct
from .e02 import MODELOS, _ts


def repete(fn, reps, warmup):
    """Roda fn() warmup + reps vezes; devolve (latências em ms, erro ou None, resultado)."""
    res = None
    try:
        for _ in range(warmup):
            res = fn()
        lat = []
        for _ in range(reps):
            t0 = now()
            res = fn()
            lat.append((now() - t0) * 1000)
        return lat, None, res
    except Exception as e:
        return [], str(e), None


def resumo(lat):
    p = pct(lat)
    return {"p50_ms": p["p50"], "p95_ms": p["p95"], "p99_ms": p["p99"]}


def pontos(devices, ns=None, prefixo="dev"):
    ns = ns or time.time_ns()
    out = []
    for i in range(devices):
        out.append((f"{prefixo}-{i:05d}", f"site-{i % 10:02d}", MODELOS[(i // 10) % 5], ns + i * 1000,
                    round(random.gauss(24 + 0.5 * (i % 10), 1.5), 2), round(random.uniform(40, 70), 1),
                    round(random.gammavariate(2, 0.5), 3), round(random.uniform(20, 100), 1)))
    return out


def lp(pts, tabela="telemetria"):
    return "\n".join(f"{tabela},device_id={p[0]},modelo={p[2]},site={p[1]} temperatura={p[4]},"
                     f"umidade={p[5]},vibracao={p[6]},bateria={p[7]} {p[3]}" for p in pts).encode()


def jsonl(pts):
    return "\n".join(json.dumps({"time": _ts(p[3]), "site": p[1], "modelo": p[2], "device_id": p[0],
                                 "temperatura": p[4], "umidade": p[5], "vibracao": p[6], "bateria": p[7]})
                     for p in pts).encode()
