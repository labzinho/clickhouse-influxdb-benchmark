"""E0. Calibração: quantos pontos/s o hub consegue enviar para um endpoint nulo?"""
import httpx

from .. import config, gen, load
from ..util import Results


def run(args):
    t = gen.read()
    if args.rows:
        t = t.slice(0, args.rows)
    res = Results("e00")
    for fmt, payloads in (("line-protocol", gen.lp_batches(t, args.batch)),
                          ("arrowstream", gen.arrow_batches(t, args.batch))):
        mb = sum(map(len, payloads)) / 2**20
        r = load.run(payloads, lambda: httpx.Client(base_url=config.NULL_URL, timeout=60),
                     lambda c, b: c.post("", content=b).raise_for_status(), args.clients)
        res.add("nulo", fmt, pontos_s=t.num_rows / r["segundos"], MiB_s=mb / r["segundos"],
                MiB=mb, segundos=r["segundos"], erros=r["erros"])
    res.table()
    return res
