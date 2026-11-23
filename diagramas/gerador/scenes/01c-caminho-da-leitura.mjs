import { CH, IX, GRAY, NOTE, BAD, WHITE, box, arrow, arr, text } from "../lib.mjs";

const els = [text(20, 10, "O caminho da leitura", 32)];
const W = 230, H = 100;

// ---------------- ClickHouse
els.push(text(20, 66, "ClickHouse", 24, CH.s));
els.push(box("cq", 20, 110, 300, H, "SELECT avg(temperatura)\nWHERE site = 'site-03'\n  AND time > now() - 1 h", WHITE, { fontSize: 16 }));
const cx = [370, 650, 930];
const csteps = ["1. Poda de partições\n(PARTITION BY dia:\nsó a partição de hoje)",
  "2. Índice esparso\nbusca binária nas\nmarcas do ORDER BY", "3. Lê só os granules\ne só as colunas\nda consulta"];
csteps.forEach((t, i) => els.push(box(`c${i}`, cx[i], 110, W, H, t, CH, { fontSize: 17 })));
els.push(arrow("cq", "c0", 320, 160, 50, 0, CH));
els.push(arrow("c0", "c1", cx[0] + W, 160, 50, 0, CH));
els.push(arrow("c1", "c2", cx[1] + W, 160, 50, 0, CH));
for (let i = 0; i < 20; i++) {
  const hit = i >= 8 && i <= 10;
  els.push(box(null, 370 + i * 39.5, 238, 36, 30, null, hit ? CH : GRAY, { roundness: null, strokeWidth: 1 }));
}
els.push(text(370, 278, "granules da partição de hoje: lidos (azul) × pulados (cinza)", 15, CH.s));
els.push(box(null, 20, 316, 1140, 50, "Por isso o ORDER BY da tabela decide quais consultas são baratas.", NOTE, { fontSize: 17, strokeWidth: 1 }));

// ---------------- InfluxDB 3 Core
const Y = 430;
els.push(text(20, Y - 44, "InfluxDB 3 Core", 24, IX.s));
els.push(box("iq", 20, Y, 300, H, "SELECT avg(temperatura)\nWHERE site = 'site-03'\n  AND time > now() - 1 h", WHITE, { fontSize: 16 }));
els.push(box("ib", 370, Y, W, H, "Buffer em memória\n(dado ainda não\npersistido)", IX, { fontSize: 17, strokeWidth: 4 }));
els.push(box("ip", 370, Y + 140, W, H, "Arquivos Parquet\npodados por tempo\n(janela de cada arquivo)", IX, { fontSize: 17 }));
els.push(box("id", 690, Y + 70, W, H, "DataFusion junta,\nordena e deduplica\n(mesma série + tempo)", IX, { fontSize: 17 }));
els.push(arrow("iq", "ib", 320, Y + 50, 50, 0, IX));
els.push(arr(170, Y + H, 370, Y + 190, IX, { via: [[170, Y + 190]], start: { id: "iq" }, end: { id: "ip" } }));
els.push(arr(370 + W, Y + 50, 690, Y + 100, IX, { start: { id: "ib" }, end: { id: "id" } }));
els.push(arr(370 + W, Y + 190, 690, Y + 140, IX, { start: { id: "ip" }, end: { id: "id" } }));
els.push(box("lim", 370, Y + 290, W + 90, 76, "mais de 432 arquivos?\nconsulta recusada (limite do Core)", BAD, { fontSize: 16 }));
els.push(arr(485, Y + 140 + H, 485, Y + 290, BAD, { strokeStyle: "dashed", start: { id: "ip" }, end: { id: "lim" } }));

// Last Value Cache
els.push(box("lq", 1010, Y, 330, 70, "SELECT * FROM\nlast_cache('telemetria')", WHITE, { fontSize: 16 }));
els.push(box("lvc", 1010, Y + 140, 330, H, "Last Value Cache\núltimo valor de cada série,\nmantido na memória", IX, { fontSize: 17 }));
els.push(arrow("lq", "lvc", 1175, Y + 70, 0, 70, IX));

els.push(box(null, 20, Y + 400, 1320, 92,
  "Medido no protótipo (30 dias, m5.xlarge): ClickHouse 0,4 s · InfluxDB com tudo no buffer 177 s ·\n" +
  "em Parquet com o limite padrão: recusa · em Parquet com limite de 5.000 arquivos: 1,5 s.\n" +
  "O buffer brilha no dado recente (E3, E6, E7); no histórico longo, contam o Parquet e a compactação.", NOTE, { fontSize: 17, strokeWidth: 1 }));
els.push(text(20, Y + 520, "Os dois evitam ler o que não precisam: o ClickHouse pela ordem dentro da part, o InfluxDB pelo tempo de cada arquivo.", 21));

export default els;
