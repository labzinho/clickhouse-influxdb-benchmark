# Imagem do hub: code-server + harness `bench` + DuckDB (+ CLI do Docker para a execução local).
# Construída a partir da raiz do repositório:  docker build -f hub/Dockerfile -t bench-hub .
# Quando estiver estável, ela vai para o repositório de imagens (ghcr.io/infobarbosa/...), como nos outros labs.
FROM codercom/code-server:4.146.0

USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

ARG DUCKDB_VERSION=2.0.0
RUN arch=$(dpkg --print-architecture) \
 && curl -fsSL "https://github.com/duckdb/duckdb/releases/download/v${DUCKDB_VERSION}/duckdb-cli-linux-${arch}.tar.gz" \
    | tar -xz -C /usr/local/bin duckdb \
 && duckdb --version

COPY --from=docker:28-cli /usr/local/bin/docker /usr/local/bin/docker

COPY requirements.txt /opt/bench-req.txt
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r /opt/bench-req.txt

# o harness fica na pasta de trabalho, para o aluno abrir e ler o código
COPY --chown=coder:coder bench /home/coder/bench/bench
COPY --chown=coder:coder sql /home/coder/bench/sql
COPY --chown=coder:coder dados /home/coder/bench/dados
COPY --chown=coder:coder caderno /home/coder/bench/caderno
COPY --chown=coder:coder casos /home/coder/bench/casos
RUN printf '#!/bin/sh\nexec env PYTHONPATH=/home/coder/bench PYTHONUNBUFFERED=1 /opt/venv/bin/python -m bench "$@"\n' \
      > /usr/local/bin/bench \
 && chmod +x /usr/local/bin/bench \
 && install -d -o coder -g coder /home/coder/bench/data /home/coder/bench/results

USER coder
ENV BENCH_DATA=/home/coder/bench/data BENCH_RESULTS=/home/coder/bench/results
WORKDIR /home/coder/bench
EXPOSE 8080
ENTRYPOINT ["/usr/bin/entrypoint.sh", "--bind-addr", "0.0.0.0:8080", "--auth", "none", "/home/coder/bench"]
