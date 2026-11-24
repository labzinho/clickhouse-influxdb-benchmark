"""bench: harness do laboratório ClickHouse × InfluxDB 3.

  bench ping                               versões dos dois bancos
  bench gen                                gera data/telemetria.parquet (30 dias, seed fixa)
  bench historico                          carrega 30 dias na base `historico` do InfluxDB (boot)
  bench run eXX [opções]                   roda um experimento e grava results/eXX-*.csv
  bench produce --rate 500                 produtor contínuo nos dois bancos
  bench sql clickhouse|influxdb "SELECT"   roda uma consulta e imprime o resultado
  bench reset clickhouse|influxdb          volta um banco ao estado inicial
  bench restart influxdb [flags do serve]  reinicia o InfluxDB com outras flags (vazio = padrão)
"""
import argparse
import importlib
import sys

from . import config, gen
from .dbs import ClickHouse, InfluxDB


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bench", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gen", help="gera o dataset (Parquet, seed fixa)")
    g.add_argument("--devices", type=int, default=500)
    g.add_argument("--days", type=int, default=30)
    g.add_argument("--step", type=int, default=120, help="segundos entre pontos")
    g.add_argument("--seed", type=int, default=42)

    sub.add_parser("ping", help="mostra a versão dos dois bancos")
    h = sub.add_parser("historico", help="carrega 30 dias na base historico do InfluxDB")
    h.add_argument("--clients", type=int, default=16)

    p = sub.add_parser("produce", help="produtor contínuo nos dois bancos")
    p.add_argument("--rate", type=int, default=500, help="pontos por segundo")
    p.add_argument("--devices", type=int, default=500)
    p.add_argument("--duration", type=int, default=0, help="segundos (0 = até Ctrl+C)")

    q = sub.add_parser("sql", help="roda uma consulta num dos bancos e imprime o resultado")
    q.add_argument("db", choices=["clickhouse", "influxdb"])
    q.add_argument("consulta")
    q.add_argument("--database", default="", help="InfluxDB: base (padrão: bench)")

    rs = sub.add_parser("reset", help="volta um banco ao estado inicial")
    rs.add_argument("db", choices=["clickhouse", "influxdb"])
    rt = sub.add_parser("restart", help="reinicia o InfluxDB com flags do influxdb3 serve")
    rt.add_argument("db", choices=["influxdb"])
    rt.add_argument("flags", nargs=argparse.REMAINDER)

    r = sub.add_parser("run", help="roda um experimento")
    r.add_argument("exp")
    r.add_argument("--rows", type=int, default=0, help="usa só as primeiras N linhas")
    r.add_argument("--batch", type=int, default=10_000)
    r.add_argument("--clients", type=int, default=16)
    r.add_argument("--settle", type=int, default=120, help="E1: espera máx. pelos merges (s)")
    r.add_argument("--sensors", type=int, default=200)
    r.add_argument("--duration", type=int, default=60)
    r.add_argument("--warm-s", type=int, default=10, help="E2: segundos iniciais descartados")
    r.add_argument("--cooldown", type=int, default=15)
    r.add_argument("--variants", default="", help="E2/E3: ex. sync,padrao")
    r.add_argument("--targets", default="", help="E8: telemetria_ingenua,telemetria_gorilla,telemetria,influxdb")
    r.add_argument("--database", default="", help="E8: base do InfluxDB (padrão: historico)")
    r.add_argument("--label", default="", help="nome da variação no CSV")
    r.add_argument("--carregar", action="store_true", help="E8: recria a base do InfluxDB (--database) com os 30 dias antes de medir")
    r.add_argument("--reps", type=int, default=10)
    r.add_argument("--warmup", type=int, default=2)
    r.add_argument("--series", default="1000,100000", help="E5: degraus de cardinalidade")
    r.add_argument("--users", default="10,50", help="E7: níveis de concorrência")
    r.add_argument("--arriscar-lvc", action="store_true",
                   help="E5/X1: consulta o Last Value Cache mesmo acima de 100 mil séries (pode derrubar o InfluxDB)")

    a = ap.parse_args(argv)
    if a.cmd == "gen":
        t = gen.telemetria(a.devices, a.days, a.step, a.seed)
        print(f"{t.num_rows:,} linhas → {gen.write(t)}".replace(",", " "))
    elif a.cmd == "ping":
        for db in (ClickHouse(), InfluxDB()):
            try:
                print(f"{db.name}: {db.version()}")
            except Exception as e:
                print(f"{db.name}: ERRO {e}")
    elif a.cmd == "historico":
        from . import historico
        historico.run(a.clients)
    elif a.cmd == "produce":
        from . import produce
        produce.run(a.rate, a.devices, a.duration)
    elif a.cmd == "sql":
        from . import sql_cli
        sql_cli.run(a.db, a.consulta, a.database)
    elif a.cmd == "reset":
        from . import control
        control.reset(a.db)
    elif a.cmd == "restart":
        from . import control
        control.restart_influxdb(a.flags)
    elif a.cmd == "run":
        mod = importlib.import_module(f".experiments.{a.exp}", __package__)
        print(mod.__doc__.strip().splitlines()[0])
        res = mod.run(a)
        print(f"\nresultados: {res.save()}")


if __name__ == "__main__":
    from .dbs import DBError
    try:
        sys.exit(main())
    except DBError as e:
        sys.exit(f"ERRO do banco: {e}")
    except KeyboardInterrupt:
        sys.exit(130)
