"""X1. Cardinalidade extrema: o E5 com 1 milhão de séries (1,8 ponto por série em 1 h)."""
from . import e05


def run(args):
    if args.series == "1000,100000":  # valor padrão do E5: aqui o degrau é 1 milhão
        args.series = "1000000"
    res = e05.run(args)
    res.exp = "x1"
    return res
