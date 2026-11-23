"""Clientes HTTP dos dois bancos, com a mesma biblioteca (httpx) dos dois lados."""
import json

import httpx

from . import config

TIMEOUT = httpx.Timeout(300.0, connect=10.0)


class DBError(RuntimeError):
    pass


class ClickHouse:
    name = "clickhouse"

    def __init__(self):
        self.url = f"http://{config.CLICKHOUSE_HOST}:{config.CLICKHOUSE_PORT}/"
        self.headers = {"X-ClickHouse-User": config.CLICKHOUSE_USER,
                        "X-ClickHouse-Key": config.CLICKHOUSE_PASSWORD}

    def client(self) -> httpx.Client:
        return httpx.Client(base_url=self.url, headers=self.headers, timeout=TIMEOUT)

    def aclient(self, limit=256) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.url, headers=self.headers, timeout=TIMEOUT,
                                 limits=httpx.Limits(max_connections=limit, max_keepalive_connections=limit))

    def exec(self, sql: str, c: httpx.Client | None = None, **settings) -> str:
        own = c is None
        c = c or self.client()
        try:
            r = c.post("", params=settings, content=sql.encode())
            if r.status_code != 200:
                raise DBError(r.text.strip()[:500])
            return r.text
        finally:
            if own:
                c.close()

    def rows(self, sql: str, c=None, **settings) -> list[dict]:
        out = self.exec(sql + "\nFORMAT JSONEachRow", c, **settings)
        return [json.loads(l) for l in out.splitlines() if l]

    def insert(self, c: httpx.Client, table: str, body: bytes, fmt="ArrowStream", **settings):
        r = c.post("", params={"query": f"INSERT INTO {table} FORMAT {fmt}", **settings}, content=body)
        if r.status_code != 200:
            raise DBError(r.text.strip()[:500])

    def version(self) -> str:
        return self.exec("SELECT version()").strip()


class InfluxDB:
    name = "influxdb"

    def __init__(self, db=None):
        self.url = f"http://{config.INFLUXDB_HOST}:{config.INFLUXDB_PORT}"
        self.db = db or config.INFLUXDB_DB

    def client(self) -> httpx.Client:
        return httpx.Client(base_url=self.url, timeout=TIMEOUT)

    def aclient(self, limit=256) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.url, timeout=TIMEOUT,
                                 limits=httpx.Limits(max_connections=limit, max_keepalive_connections=limit))

    def write_params(self, no_sync=False):
        p = {"db": self.db, "precision": "nanosecond"}
        if no_sync:
            p["no_sync"] = "true"
        return p

    def write(self, c: httpx.Client, body: bytes, no_sync=False):
        r = c.post("/api/v3/write_lp", params=self.write_params(no_sync), content=body)
        if r.status_code not in (200, 204):
            raise DBError(r.text.strip()[:500])

    def rows(self, sql: str, c=None, db=None) -> list[dict]:
        own = c is None
        c = c or self.client()
        try:
            r = c.post("/api/v3/query_sql", json={"db": db or self.db, "q": sql, "format": "jsonl"})
            if r.status_code != 200:
                raise DBError(r.text.strip()[:500])
            return [json.loads(l) for l in r.text.splitlines() if l]
        finally:
            if own:
                c.close()

    def version(self) -> str:
        with self.client() as c:
            r = c.get("/ping")
            return r.json().get("version", "?") if r.status_code == 200 else f"ping {r.status_code}"
