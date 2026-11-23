import { CH, IX, GRAY, NOTE, WHITE, box, frame, text } from "../lib.mjs";

const els = [text(20, 10, "Os dois guardam por coluna", 32)];

// ---------- ClickHouse: uma part = um diretório, um arquivo por coluna
els.push(...frame(20, 70, 700, 490, "ClickHouse: uma part (um diretório)", CH));
els.push(text(36, 102, "20261122_1_8_1/  ·  linhas ordenadas pelo ORDER BY", 16, CH.s));
const cols = ["time", "site", "device_id", "temperatura", "umidade …"];
const CW = 112, CG = 18, CX = 54;
cols.forEach((c, i) => {
  const x = CX + i * (CW + CG);
  els.push(text(x + 4, 140, `${c.split(" ")[0]}.bin`, 15, CH.s));
  ["granule 0", "granule 1", "granule 2", "…"].forEach((g, j) =>
    els.push(box(null, x, 168 + j * 50, CW, 50, g, CH, { fontSize: 14, roundness: null, strokeWidth: 1 })));
});
els.push(box(null, CX, 392, 5 * CW + 4 * CG, 64,
  "primary.idx: uma marca por granule (8.192 linhas)\níndice esparso: pequeno, fica na memória", WHITE, { fontSize: 16 }));
els.push(text(CX, 476, "+ arquivos de marcas (.cmrk), checksums, partition.dat ...", 15, GRAY.s));
els.push(text(CX, 504, "merges juntam parts pequenas em parts maiores", 15, GRAY.s));

// ---------- InfluxDB: um arquivo Parquet por janela de tempo
els.push(...frame(780, 70, 700, 490, "InfluxDB 3: um arquivo Parquet", IX));
els.push(text(796, 102, ".../2026-11-22/18-10/0000000069.parquet  ·  janela de 10 min", 16, IX.s));
const chunks = ["time", "device_id", "modelo", "site", "temperatura …"];
[["row group 1", 140], ["row group 2", 272]].forEach(([rg, y]) => {
  els.push(box(null, 800, y, 660, 118, null, { s: IX.s, b: "#f3f0ff" }, { roundness: null, strokeWidth: 1 }));
  els.push(text(812, y + 8, rg, 15, IX.s));
  chunks.forEach((c, i) =>
    els.push(box(null, 812 + i * (CW + 16), y + 36, CW, 70, `${c.split(" ")[0]}\n(páginas)`, IX, { fontSize: 14, roundness: null, strokeWidth: 1 })));
});
els.push(box(null, 800, 404, 660, 64,
  "footer: schema + mínimo/máximo de cada column chunk\n(é o que permite pular arquivos e row groups)", WHITE, { fontSize: 16 }));
els.push(text(800, 476, "+ o catálogo do InfluxDB sabe a janela de tempo de cada arquivo", 15, GRAY.s));
els.push(text(800, 504, "no Core, nenhum processo junta os arquivos depois", 15, GRAY.s));

// ---------- conclusão
els.push(box(null, 20, 590, 1460, 92,
  "Iguais: colunar, comprimido coluna a coluna, imutável (nada é editado no lugar) e ordenado.\n" +
  "Diferentes: o ClickHouse usa formato próprio e junta parts em segundo plano; o Parquet é um formato aberto\n" +
  "(DuckDB, Spark e pandas leem o mesmo arquivo) e, no InfluxDB 3 Core, nunca é compactado.", NOTE, { fontSize: 17, strokeWidth: 1 }));
els.push(text(20, 712, "A diferença não está em \"colunar ou não\": está em quem ordena, quem junta os arquivos e quem mais consegue lê-los.", 21));

export default els;
