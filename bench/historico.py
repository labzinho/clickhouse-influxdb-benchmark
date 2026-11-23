"""bench historico: carrega 30 dias de telemetria, os pedidos e os clientes na base `historico` do InfluxDB.

Roda uma vez, no boot do hub. O InfluxDB só persiste esse histórico em Parquet no snapshot
forçado, cerca de 1 h depois (`--force-snapshot-max-age`); quando o aluno chega ao E8, ele já está em disco.
Os pedidos ficam também em data/pedidos.parquet, para o E9 carregar exatamente os mesmos no ClickHouse.
"""
import time

import pyarrow.parquet as pq

from . import config, gen, load
from .dbs import InfluxDB


def _com_retentativa(send, tentativas=5):
    """Na carga do boot, um lote que falha (banco reiniciando, rede) é reenviado."""
    def f(c, b):
        for i in range(tentativas):
            try:
                return send(c, b)
            except Exception:
                if i == tentativas - 1:
                    raise
                time.sleep(3)
    return f


def _conta(ix, tabela):
    try:
        return ix.rows(f"SELECT count(*) AS n FROM {tabela}")[0]["n"]
    except Exception:
        return 0


def run(clients=16):
    ix = InfluxDB(db=config.HISTORICO_DB)
    if not _conta(ix, "telemetria"):
        t = gen.telemetria()
        gen.write(t, "historico")
        t0 = time.time()
        r = load.run(gen.lp_batches(t), ix.client, _com_retentativa(lambda c, b: ix.write(c, b)), clients)
        print(f"  telemetria: {t.num_rows:,} pontos em {time.time() - t0:.0f} s ({r['erros']} erros)".replace(",", " "))
    else:
        print("  telemetria: já carregada")
    if not _conta(ix, "pedidos"):
        p = gen.pedidos()
        config.DATA.mkdir(parents=True, exist_ok=True)
        pq.write_table(p, gen.path("pedidos"), compression="zstd")
        t0 = time.time()
        r = load.run(gen.lp_pedidos(p), ix.client, _com_retentativa(lambda c, b: ix.write(c, b)), clients)
        with ix.client() as c:
            ix.write(c, gen.lp_clientes(gen.clientes()))
        print(f"  pedidos: {p.num_rows:,} em {time.time() - t0:.0f} s ({r['erros']} erros); clientes: 14 038".replace(",", " "))
    else:
        print("  pedidos e clientes: já carregados")
