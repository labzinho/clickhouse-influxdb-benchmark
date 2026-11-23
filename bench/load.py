"""Carga em lote com N clientes concorrentes (payloads já serializados em memória)."""
from concurrent.futures import ThreadPoolExecutor
import threading

from . import util


def run(payloads: list[bytes], make_client, send, clients=4) -> dict:
    """Envia todos os payloads. `send(c, body)` faz um POST e levanta exceção em erro."""
    lat, errors = [], []
    lock = threading.Lock()
    it = iter(range(len(payloads)))

    def worker():
        with make_client() as c:
            while True:
                with lock:
                    i = next(it, None)
                if i is None:
                    return
                t0 = util.now()
                try:
                    send(c, payloads[i])
                except Exception as e:
                    errors.append(str(e)[:300])
                lat.append(util.now() - t0)

    t0 = util.now()
    with ThreadPoolExecutor(clients) as ex:
        for f in [ex.submit(worker) for _ in range(clients)]:
            f.result()
    wall = util.now() - t0
    p = util.pct([x * 1000 for x in lat])
    return {"segundos": wall, "lotes": len(payloads), "erros": len(errors),
            "lote_p50_ms": p["p50"], "lote_p99_ms": p["p99"], "_errors": errors[:3]}
