"""Agente de controle das máquinas dos bancos (porta 7000, só para o Security Group do lab).

Roda nas duas máquinas de banco (PAPEL=clickhouse ou PAPEL=influxdb) e atende o hub:
  GET  /status                    flags atuais do InfluxDB
  POST /restart {"args": "..."}   (influxdb) grava as flags em $CONTROLE/influxdb.args e reinicia o container
  POST /drop-caches               esvazia o cache de páginas do sistema operacional (X5: cache frio)
  GET  /arquivo?path=<relativo>   (influxdb) devolve um arquivo Parquet do InfluxDB, só leitura (X2)
Só usa a biblioteca padrão do Python.
"""
import json
import os
import shlex
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAPEL = os.environ.get("PAPEL", "influxdb")
CONTROLE = os.environ.get("CONTROLE", "/var/lib/bench/controle")
ARGS = os.path.join(CONTROLE, "influxdb.args")
CONTAINER = os.environ.get("INFLUXDB_CONTAINER", "influxdb")
# onde o volume ix-data do Docker guarda os dados do InfluxDB (node0/dbs/... ficam aqui dentro)
DADOS_INFLUX = os.path.realpath(os.environ.get("DADOS_INFLUX", "/var/lib/docker/volumes/ix-data/_data/data"))
PERMITIDAS = ("--query-file-limit", "--gen1-duration", "--wal-flush-interval", "--wal-files-per-snapshot",
              "--force-snapshot-max-age", "--force-snapshot-mem-size")


def valida(args):
    """Só pares `--flag valor` (ou `--flag=valor`) com flags da lista e valores simples."""
    i = 0
    while i < len(args):
        flag, _, valor = args[i].partition("=")
        if flag not in PERMITIDAS:
            return f"flag não permitida: {args[i]}"
        if not valor:
            if i + 1 >= len(args):
                return f"falta o valor de {flag}"
            i += 1
            valor = args[i]
        if not valor.replace(".", "").replace("%", "").isalnum():
            return f"valor inválido para {flag}: {valor}"
        i += 1
    return None


def arquivo_permitido(rel):
    """Caminho relativo a um .parquet dentro dos dados do InfluxDB (nada fora dali)."""
    if not rel.endswith(".parquet"):
        return None
    alvo = os.path.realpath(os.path.join(DADOS_INFLUX, rel))
    if not alvo.startswith(DADOS_INFLUX + os.sep) or not os.path.isfile(alvo):
        return None
    return alvo


def ler_args():
    try:
        return open(ARGS).read().strip()
    except FileNotFoundError:
        return ""


def pronto(timeout=120):
    fim = time.time() + timeout
    while time.time() < fim:
        try:
            urllib.request.urlopen("http://localhost:8181/health", timeout=2)
            return True
        except Exception:
            time.sleep(1)
    return False


class H(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/status":
            return self._json(200, {"papel": PAPEL, "args": ler_args()})
        if url.path == "/arquivo" and PAPEL == "influxdb":
            rel = urllib.parse.parse_qs(url.query).get("path", [""])[0]
            alvo = arquivo_permitido(rel)
            if not alvo:
                return self._json(404, {"erro": "arquivo não encontrado ou fora dos dados do InfluxDB"})
            self.send_response(200)
            self.send_header("content-type", "application/octet-stream")
            self.send_header("content-length", str(os.path.getsize(alvo)))
            self.end_headers()
            with open(alvo, "rb") as f:
                shutil.copyfileobj(f, self.wfile)
            return
        self._json(404, {"erro": "rota desconhecida"})

    def do_POST(self):
        n = int(self.headers.get("content-length") or 0)
        corpo = self.rfile.read(n) or b"{}"
        if self.path == "/drop-caches":
            t0 = time.time()
            os.sync()
            with open("/proc/sys/vm/drop_caches", "w") as f:
                f.write("3\n")
            return self._json(200, {"segundos": round(time.time() - t0, 2)})
        if self.path != "/restart" or PAPEL != "influxdb":
            return self._json(404, {"erro": "rota desconhecida"})
        args = shlex.split(json.loads(corpo).get("args", ""))
        if (erro := valida(args)):
            return self._json(400, {"erro": erro, "permitidas": PERMITIDAS})
        with open(ARGS, "w") as f:
            f.write(shlex.join(args))
        t0 = time.time()
        subprocess.run(["docker", "restart", CONTAINER], check=True, capture_output=True)
        ok = pronto()
        self._json(200 if ok else 504, {"args": ler_args(), "segundos": round(time.time() - t0, 1), "pronto": ok})

    def log_message(self, fmt, *a):
        print(self.address_string(), fmt % a, flush=True)


if __name__ == "__main__":
    os.makedirs(CONTROLE, exist_ok=True)
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORTA", "7000"))), H).serve_forever()
