"""Gera o dataset de telemetria (seed fixa) e serializa os payloads de cada banco.

O mesmo Parquet alimenta os dois bancos. Cada banco recebe o formato que a
documentação dele recomenda: Line Protocol (InfluxDB) e ArrowStream (ClickHouse).
"""
import io
import time

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from . import config

SITES = [f"site-{i:02d}" for i in range(10)]
MODELOS = ["A100", "B200", "C300", "D400", "E500"]


def telemetria(devices=500, days=30, step_s=120, seed=42, end_ns=None, span_s=None) -> pa.Table:
    """devices × (days·86400/step_s) linhas, em ordem de tempo (como chegariam ao vivo)."""
    rng = np.random.default_rng(seed)
    step_ns = int(step_s * 1_000_000_000)
    if end_ns is None:
        end_ns = (time.time_ns() // step_ns) * step_ns
    n_ts = int(round((span_s or days * 86400) / step_s))
    ts = end_ns - np.arange(n_ts - 1, -1, -1, dtype=np.int64) * step_ns

    dev = np.tile(np.arange(devices), n_ts)
    t = np.repeat(ts, devices)
    n = len(t)
    # devices não são sincronizados: cada um tem sua fase dentro do intervalo, com jitter,
    # carimbado em milissegundos; as linhas chegam em ordem de tempo (como ao vivo)
    fase_ns = rng.integers(0, step_ns, devices)[dev]
    jitter = rng.normal(0, 0.2e9, n).astype(np.int64)
    t = (t - step_ns + fase_ns + jitter) // 1_000_000 * 1_000_000
    order = np.argsort(t, kind="stable")
    t, dev = t[order], dev[order]
    t_s = t / 1e9
    dia = np.sin(2 * np.pi * ((t_s % 86400) / 86400 - 0.25))  # pico às 12h UTC

    site_idx = dev % len(SITES)
    modelo_idx = (dev // len(SITES)) % len(MODELOS)
    off = rng.normal(0, 1.5, devices)[dev]  # cada device tem seu "jeito"
    fase = rng.uniform(0, 7, devices)[dev]

    temperatura = np.round(22 + 0.5 * site_idx + off + 4 * dia + rng.normal(0, 0.3, n), 2)
    umidade = np.round(55 - 10 * dia + rng.normal(0, 1.0, n), 1)
    vibracao = np.round(rng.gamma(2.0, 0.5, n) + 0.2 * modelo_idx, 3)
    bateria = np.round(100 - ((t_s / 86400 + fase) % 7) / 7 * 80, 1)

    def dict_col(idx, values):
        return pa.DictionaryArray.from_arrays(pa.array(idx, pa.int32()), pa.array(values))

    return pa.table({
        "time": pa.array(t, pa.timestamp("ns", tz="UTC")),
        "site": dict_col(site_idx, SITES),
        "modelo": dict_col(modelo_idx, MODELOS),
        "device_id": dict_col(dev,[f"dev-{i:05d}" for i in range(devices)]),
        "temperatura": temperatura,
        "umidade": umidade,
        "vibracao": vibracao,
        "bateria": bateria,
    })


def path(name="telemetria"):
    return config.DATA / f"{name}.parquet"


def write(table: pa.Table, name="telemetria"):
    config.DATA.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, path(name), compression="zstd")
    return path(name)


def read(name="telemetria") -> pa.Table:
    if not path(name).exists():
        raise SystemExit(f"{path(name)} não existe: rode `bench gen` primeiro (passo 2.a.1 do README)")
    return pq.read_table(path(name))


# ---------------------------------------------------------------- payloads

def _plain(table: pa.Table) -> pa.Table:
    cols = {}
    for f in table.schema:
        c = table[f.name]
        if pa.types.is_dictionary(f.type):
            c = pc.cast(c, pa.string())
        cols[f.name] = c
    return pa.table(cols)


def arrow_batches(table: pa.Table, batch=10_000) -> list[bytes]:
    """Um ArrowStream por lote (corpo de INSERT ... FORMAT ArrowStream)."""
    table = _plain(table).combine_chunks()
    out = []
    for off in range(0, table.num_rows, batch):
        sl = table.slice(off, batch)
        sink = io.BytesIO()
        with pa.ipc.new_stream(sink, sl.schema) as w:
            w.write_table(sl)
        out.append(sink.getvalue())
    return out


def lp_batches(table: pa.Table, batch=10_000, measurement="telemetria") -> list[bytes]:
    """Line Protocol, uma linha por ponto, tags em ordem alfabética, timestamp em ns."""
    table = _plain(table).combine_chunks()
    out = []
    for off in range(0, table.num_rows, batch):
        sl = table.slice(off, batch)
        s = lambda c: pc.cast(sl[c], pa.string())
        tns = pc.cast(pc.cast(sl["time"], pa.int64()), pa.string())
        line = pc.binary_join_element_wise(
            f"{measurement},device_id=", s("device_id"), ",modelo=", s("modelo"), ",site=", s("site"),
            " temperatura=", s("temperatura"), ",umidade=", s("umidade"),
            ",vibracao=", s("vibracao"), ",bateria=", s("bateria"), " ", tns, "\n",
            "",
        ).combine_chunks()
        offsets = np.frombuffer(line.buffers()[1], dtype=np.int32)
        data = line.buffers()[2]
        out.append(data.to_pybytes()[offsets[line.offset]:offsets[line.offset + len(line)]])
    return out


# ---------------------------------------------------------------- pedidos (E9)

PRODUTOS = [  # produto, departamento, preço base
    ("geladeira", "eletrodomesticos", 3299.0), ("fogao", "eletrodomesticos", 1499.0),
    ("micro-ondas", "eletrodomesticos", 699.0), ("lava-loucas", "eletrodomesticos", 2599.0),
    ("notebook", "informatica", 4299.0), ("monitor", "informatica", 1199.0), ("teclado", "informatica", 189.0),
    ("mouse", "informatica", 99.0), ("smartphone", "telefonia", 2499.0), ("fone", "telefonia", 299.0),
    ("carregador", "telefonia", 129.0), ("televisor", "eletronicos", 3599.0), ("soundbar", "eletronicos", 999.0),
    ("cafeteira", "cozinha", 399.0), ("liquidificador", "cozinha", 229.0), ("panela", "cozinha", 159.0),
    ("sofa", "moveis", 2899.0), ("cadeira", "moveis", 499.0), ("mesa", "moveis", 1299.0),
    ("tenis", "esporte", 399.0), ("bicicleta", "esporte", 1899.0), ("livro", "livros", 69.0),
]


def clientes() -> pa.Table:
    """Os 14.038 clientes do lab colunar (dados/clientes.csv.gz)."""
    import pyarrow.csv as pacsv
    t = pacsv.read_csv(config.ROOT / "dados" / "clientes.csv.gz",
                       parse_options=pacsv.ParseOptions(delimiter=";"))
    return t.select(["id", "nome", "cidade", "uf"])


def pedidos(n=5_000_000, days=30, seed=42, end_ns=None, n_clientes=14_038) -> pa.Table:
    rng = np.random.default_rng(seed)
    end_ns = end_ns or time.time_ns()
    span = days * 86400 * 1_000_000_000
    t = np.sort(rng.choice(span, n, replace=False)) + (end_ns - span)  # timestamps distintos
    prod = rng.integers(0, len(PRODUTOS), n)
    base = np.array([p[2] for p in PRODUTOS])[prod]
    preco = np.round(base * rng.uniform(0.85, 1.15, n), 2)
    cliente = (rng.zipf(1.3, n) % n_clientes) + 1  # poucos clientes compram muito
    return pa.table({
        "time": pa.array(t, pa.timestamp("ns", tz="UTC")),
        "pedido_id": pa.array(np.arange(1, n + 1), pa.int64()),
        "cliente_id": pa.array(cliente, pa.int64()),
        "produto": pa.array([PRODUTOS[i][0] for i in range(len(PRODUTOS))]).take(pa.array(prod)),
        "departamento": pa.array([PRODUTOS[i][1] for i in range(len(PRODUTOS))]).take(pa.array(prod)),
        "quantidade": pa.array(rng.integers(1, 4, n), pa.int64()),
        "preco": preco,
    })


def lp_pedidos(table: pa.Table, batch=10_000) -> list[bytes]:
    out = []
    for off in range(0, table.num_rows, batch):
        sl = table.slice(off, batch)
        s = lambda c: pc.cast(sl[c], pa.string())
        line = pc.binary_join_element_wise(
            "pedidos,departamento=", s("departamento"), ",produto=", s("produto"),
            " pedido_id=", s("pedido_id"), "i,cliente_id=", s("cliente_id"), "i,quantidade=", s("quantidade"),
            "i,preco=", s("preco"), " ", pc.cast(pc.cast(sl["time"], pa.int64()), pa.string()), "\n", "",
        ).combine_chunks()
        offsets = np.frombuffer(line.buffers()[1], dtype=np.int32)
        out.append(line.buffers()[2].to_pybytes()[offsets[line.offset]:offsets[line.offset + len(line)]])
    return out


def lp_clientes(table: pa.Table) -> bytes:
    """Cada cliente vira um ponto (o InfluxDB só guarda séries temporais), com um timestamp fixo por cliente."""
    esc = lambda v: v.replace("\\", "\\\\").replace('"', '\\"')
    base = 1_000_000_000_000_000_000  # 2001-09-09: só para o ponto existir numa linha do tempo
    linhas = [f'clientes,uf={uf} cliente_id={i}i,nome="{esc(nome)}",cidade="{esc(cid)}" {base + i}'
              for i, nome, cid, uf in zip(*(table[c].to_pylist() for c in ("id", "nome", "cidade", "uf")))]
    return "\n".join(linhas).encode()
