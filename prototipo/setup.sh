#!/usr/bin/env bash
# Prepara as 3 máquinas criadas pelo aws-up.sh: bancos nas duas primeiras, harness no hub.
#   ./setup.sh            # tudo
#   ./setup.sh ssh hub    # abre um shell (ou roda um comando) numa das máquinas
set -euo pipefail
cd "$(dirname "$0")"
source .state/resources.env
SSH="ssh -i .state/key.pem -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=.state/known_hosts -o LogLevel=ERROR"
pub() { v=${1^^}_PUB; echo ${!v}; }
on() { local r=$1; shift; $SSH ubuntu@$(pub $r) "$@"; }

if [[ "${1:-}" == ssh ]]; then shift; on "$@"; exit; fi
if [[ "${1:-}" == sync ]]; then  # reenvia o código do harness para o hub
  tar -C .. -czf .state/repo.tgz bench sql requirements.txt
  scp -q -i .state/key.pem -o UserKnownHostsFile=.state/known_hosts .state/repo.tgz ubuntu@$(pub hub):
  on hub 'tar -C bench-repo -xzf repo.tgz'; exit
fi

for r in clickhouse influxdb hub; do
  until on $r 'command -v docker >/dev/null && groups | grep -q docker' 2>/dev/null; do sleep 5; done
  echo "$r: docker pronto"
done

for r in clickhouse influxdb; do
  scp -q -i .state/key.pem -o UserKnownHostsFile=.state/known_hosts db-up.sh ubuntu@$(pub $r):
  on $r "./db-up.sh $r" &
done
wait

tar -C .. -czf .state/repo.tgz bench sql requirements.txt
scp -q -i .state/key.pem -o UserKnownHostsFile=.state/known_hosts .state/repo.tgz ubuntu@$(pub hub):
on hub bash -s <<EOF
set -e
mkdir -p bench-repo && tar -C bench-repo -xzf repo.tgz
cd bench-repo && python3 -m venv .venv && .venv/bin/pip -q install -r requirements.txt
cat > ~/env.sh <<E2
export CLICKHOUSE_HOST=$CLICKHOUSE_PRIV INFLUXDB_HOST=$INFLUXDB_PRIV PYTHONUNBUFFERED=1
alias bench='cd ~/bench-repo && .venv/bin/python -m bench'
E2
printf 'server { listen 8099; client_max_body_size 64m; location / { return 204; } }\n' > ~/null.conf
docker rm -f nullsink >/dev/null 2>&1 || true
docker run -d --name nullsink --net host -v ~/null.conf:/etc/nginx/conf.d/default.conf:ro nginx:1.29-alpine >/dev/null
EOF
on hub 'source ~/env.sh; cd ~/bench-repo && .venv/bin/python -m bench ping'
