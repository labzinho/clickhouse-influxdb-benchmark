import { CH, IX, GRAY, NOTE, WHITE, box, frame, arr, line, text } from "../lib.mjs";

const els = [text(20, 10, "Quando um nó não basta", 32)];

// ---------------- ClickHouse distribuído
els.push(text(20, 62, "ClickHouse (open source)", 24, CH.s));
els.push(box("cc", 245, 106, 250, 56, "Cliente (SQL)", WHITE, { fontSize: 17 }));
els.push(box("cd", 195, 200, 350, 70, "tabela Distributed\n(entra por qualquer nó)", CH, { fontSize: 17 }));
els.push(arr(370, 162, 370, 200, WHITE, { start: { id: "cc" }, end: { id: "cd" } }));
[["Shard 1", 40], ["Shard 2", 390]].forEach(([nm, x], k) => {
  els.push(...frame(x, 320, 310, 200, nm, CH, { titleSize: 17 }));
  els.push(box(`r${k}a`, x + 16, 362, 132, 136, "réplica A\nMergeTree\nem disco\nlocal", CH, { fontSize: 16 }));
  els.push(box(`r${k}b`, x + 162, 362, 132, 136, "réplica B\nMergeTree\nem disco\nlocal", CH, { fontSize: 16 }));
});
els.push(arr(300, 270, 195, 320, CH));
els.push(arr(440, 270, 545, 320, CH));
els.push(box("kp", 195, 566, 350, 70, "ClickHouse Keeper (3 nós)\ncoordena a replicação", CH, { fontSize: 17 }));
els.push(line(300, 566, 195, 520, CH.s, { strokeStyle: "dashed", strokeWidth: 2 }));
els.push(line(440, 566, 545, 520, CH.s, { strokeStyle: "dashed", strokeWidth: 2 }));
els.push(box(null, 20, 666, 700, 92,
  "Cada nó guarda os próprios dados: armazenamento e\ncomputação juntos. O ClickHouse Cloud separa os dois\n(SharedMergeTree sobre object store).", NOTE, { fontSize: 17, strokeWidth: 1 }));

// ---------------- InfluxDB 3 Enterprise
els.push(text(780, 62, "InfluxDB 3 Enterprise (comercial)", 24, IX.s));
els.push(box("iw", 800, 106, 280, 56, "Telegraf / clientes (LP)", WHITE, { fontSize: 17 }));
els.push(box("ir", 1180, 106, 280, 56, "dashboards / SQL", WHITE, { fontSize: 17 }));
els.push(box("ii", 800, 200, 280, 96, "nós de ingestão\n(--mode ingest)\nWAL + buffer", IX, { fontSize: 17 }));
els.push(box("iq", 1180, 200, 280, 96, "nós de consulta\n(--mode query)\ncaches", IX, { fontSize: 17 }));
els.push(arr(940, 162, 940, 200, WHITE, { start: { id: "iw" }, end: { id: "ii" } }));
els.push(arr(1320, 162, 1320, 200, WHITE, { start: { id: "ir" }, end: { id: "iq" } }));
els.push(box("os", 860, 360, 540, 100, "object store compartilhado (S3)\nParquet + WAL + catálogo", { s: IX.s, b: "#f3f0ff" }, { fontSize: 18, strokeWidth: 3 }));
els.push(arr(940, 296, 940, 360, IX, { start: { id: "ii" }, end: { id: "os" } }));
els.push(arr(1320, 360, 1320, 296, IX, { start: { id: "os" }, end: { id: "iq" } }));
els.push(box("ic", 800, 524, 280, 96, "compactor\n(--mode compact)\njunta arquivos pequenos", IX, { fontSize: 17 }));
els.push(box("ip", 1180, 524, 280, 96, "Processing Engine\n(--mode process)\nplugins em Python", IX, { fontSize: 17 }));
els.push(arr(920, 524, 920, 460, IX, { startArrowhead: "arrow", start: { id: "ic" }, end: { id: "os" } }));
els.push(arr(1320, 524, 1320, 460, IX, { startArrowhead: "arrow", start: { id: "ip" }, end: { id: "os" } }));
els.push(box(null, 780, 666, 700, 92,
  "InfluxDB 3 Core: um nó só faz tudo (ingestão, consulta\ne plugins), sem compactor e sem réplica de leitura.", GRAY, { fontSize: 17, strokeStyle: "dashed" }));

els.push(text(20, 790, "Os dois escalam; o que muda é o modelo: nós com disco próprio (ClickHouse open source) ×", 21));
els.push(text(20, 822, "computação separada sobre um object store compartilhado (InfluxDB 3 Enterprise).", 21));

export default els;
