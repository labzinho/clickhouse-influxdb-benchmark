import { CH, IX, GRAY, NOTE, WHITE, box, arr, text } from "../lib.mjs";

const HUB = { s: "#495057", b: "#f8f9fa" };
const els = [text(20, 10, "O harness: os mesmos dados, um banco de cada vez", 32)];

els.push(box("gen", 20, 90, 240, 84, "bench gen\nseed fixa", HUB));
els.push(box("pq", 320, 90, 260, 84, "data/telemetria.parquet\n10,8 milhões de linhas", WHITE, { fontSize: 17 }));
els.push(arr(260, 132, 320, 132, HUB, { start: { id: "gen" }, end: { id: "pq" } }));

els.push(box("lp", 660, 40, 300, 76, "Line Protocol\n(pré-serializado em memória)", IX, { fontSize: 16 }));
els.push(box("ar", 660, 150, 300, 76, "ArrowStream\n(pré-serializado em memória)", CH, { fontSize: 16 }));
els.push(arr(580, 120, 660, 78, IX, { start: { id: "pq" }, end: { id: "lp" } }));
els.push(arr(580, 146, 660, 188, CH, { start: { id: "pq" }, end: { id: "ar" } }));

els.push(box("run", 1040, 90, 260, 84, "bench run eXX\nN clientes, um banco\nde cada vez", HUB, { fontSize: 17 }));
els.push(arr(960, 78, 1040, 120, IX, { start: { id: "lp" }, end: { id: "run" } }));
els.push(arr(960, 188, 1040, 146, CH, { start: { id: "ar" }, end: { id: "run" } }));

els.push(box("ix", 1040, 290, 260, 76, "InfluxDB 3 Core\n/api/v3/write_lp", IX, { fontSize: 17 }));
els.push(box("ch", 1340, 290, 260, 76, "ClickHouse\nINSERT … FORMAT", CH, { fontSize: 17 }));
els.push(arr(1140, 174, 1140, 290, IX, { start: { id: "run" }, end: { id: "ix" } }));
els.push(arr(1260, 174, 1440, 290, CH, { start: { id: "run" }, end: { id: "ch" } }));
els.push(box("nul", 1340, 90, 260, 84, "endpoint nulo (E0)\nmede o gerador", GRAY, { fontSize: 17, strokeStyle: "dashed" }));
els.push(arr(1300, 132, 1340, 132, GRAY, { strokeStyle: "dashed", start: { id: "run" }, end: { id: "nul" } }));

els.push(box("prod", 660, 290, 300, 76, "bench produce --rate\n(ao vivo, nos dois)", HUB, { fontSize: 17 }));
els.push(arr(960, 328, 1040, 328, HUB, { start: { id: "prod" }, end: { id: "ix" } }));
els.push(arr(810, 366, 1470, 366, HUB, { via: [[810, 400], [1470, 400]], start: { id: "prod" }, end: { id: "ch" } }));

els.push(box("csv", 20, 470, 300, 84, "results/eXX-*.csv\np50 · p95 · p99, CPU, disco", NOTE, { fontSize: 17 }));
els.push(arr(1080, 174, 170, 470, HUB, { strokeStyle: "dashed", via: [[1080, 250], [170, 250]], start: { id: "run" }, end: { id: "csv" } }));
els.push(text(190, 262, "cada experimento imprime a tabela e grava um CSV", 15, "#495057"));

els.push(box("ne", 1190, 470, 300, 84, "node_exporter\nnas duas máquinas de banco", GRAY, { fontSize: 17 }));
els.push(box("prom", 760, 470, 300, 84, "Prometheus", WHITE));
els.push(arr(1190, 512, 1060, 512, GRAY, { strokeStyle: "dashed", start: { id: "ne" }, end: { id: "prom" } }));
els.push(box("gr", 390, 610, 300, 84, "Grafana\npainéis lado a lado", WHITE));
els.push(arr(910, 554, 690, 650, WHITE, { start: { id: "prom" }, end: { id: "gr" } }));
els.push(arr(170, 554, 390, 650, NOTE, { start: { id: "csv" }, end: { id: "gr" } }));
els.push(arr(1170, 366, 690, 666, IX, { strokeStyle: "dotted", via: [[1170, 440], [1120, 440], [1120, 666]], start: { id: "ix" }, end: { id: "gr" } }));
els.push(arr(1580, 366, 690, 682, CH, { strokeStyle: "dotted", via: [[1580, 682]], start: { id: "ch" }, end: { id: "gr" } }));
els.push(text(740, 700, "o Grafana também consulta os dois bancos (o mesmo dashboard em cada um)", 15, "#495057"));

els.push(box(null, 20, 750, 1580, 64,
  "Regras: o gerador nunca é o gargalo (E0) · mesmo dataset nos dois · cada banco no formato que a documentação dele recomenda · " +
  "um banco por vez · aquecer, repetir e relatar percentis.", NOTE, { fontSize: 16, strokeWidth: 1 }));

// desloca tudo (menos o título) para baixo
for (const e of els.slice(1)) e.y += 50;
export default els;
