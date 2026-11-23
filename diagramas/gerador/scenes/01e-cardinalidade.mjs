import { CH, IX, GRAY, NOTE, OK, BAD, WHITE, box, text } from "../lib.mjs";

const els = [text(20, 10, "Cardinalidade: de 1 mil para 100 mil séries", 32)];
els.push(text(20, 62, "O mesmo volume de pontos (1 h de dados); só muda o número de device_id distintos. O que cresce em cada um?", 19));

const GROWS = { s: "#e8590c", b: "#ffe8cc" };
const rows = (x, title, c, items) => {
  els.push(text(x, 112, title, 24, c.s));
  items.forEach(([t, badge, kind], i) => {
    const y = 156 + i * 104;
    const style = kind === "old" ? { strokeStyle: "dashed" } : {};
    els.push(box(null, x, y, 470, 88, t, kind === "old" ? GRAY : c, { fontSize: 17, ...style }));
    const bc = { grows: GROWS, flat: OK, worse: BAD, old: GRAY }[kind];
    els.push(box(null, x + 486, y, 200, 88, badge, bc, { fontSize: 17, ...style }));
  });
};
rows(20, "InfluxDB 3", IX, [
  ["Last Value Cache\numa linha por série, na memória", "cresce 100×", "grows"],
  ["Distinct Value Cache\nvalores distintos de cada tag", "cresce 100×", "grows"],
  ["Parquet: dicionário de device_id\nem cada arquivo; menos pontos\nseguidos da mesma série", "compressão\npiora", "worse"],
  ["v1/v2: índice de séries (TSI)\nera o gargalo da alta cardinalidade.\nNo v3, colunar, ele não existe.", "história", "old"],
]);
rows(780, "ClickHouse", CH, [
  ["índice primário esparso\numa marca a cada 8.192 linhas", "não cresce", "flat"],
  ["LowCardinality(device_id)\no dicionário compensa até\n~10 mil valores distintos", "acima disso,\natrapalha", "worse"],
  ["ORDER BY (site, device_id, time)\nmenos pontos seguidos da\nmesma série em cada granule", "compressão\npiora", "worse"],
  ["por isso a tabela ajustada usa\nString (e não LowCardinality)\npara device_id", "decisão de\nmodelagem", "flat"],
]);
els.push(box(null, 20, 586, 1446, 64,
  "Nos dois: GROUP BY device_id monta uma tabela com 100 mil chaves na memória da consulta, e cada série tem menos pontos para comprimir.",
  NOTE, { fontSize: 17, strokeWidth: 1 }));
els.push(text(20, 676, "O E5 mede: ingestão, RAM do servidor, disco, GROUP BY device_id na última hora e o tamanho do Last Value Cache.", 21));

export default els;
