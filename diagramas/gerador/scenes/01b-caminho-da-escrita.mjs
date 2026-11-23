import { CH, IX, GRAY, NOTE, box, arrow, text } from "../lib.mjs";

const W = 200, H = 96, GAP = 60;
const X = (i) => 20 + i * (W + GAP);
const Y1 = 110, Y2 = 480;

export default [
  text(20, 10, "O caminho da escrita", 32),

  // ---------------- ClickHouse ----------------
  text(20, 66, "ClickHouse", 24, CH.s),
  box("c1", X(0), Y1, W, H, "Cliente\nINSERT", CH),
  box("c2", X(1), Y1, W, H, "async_insert\n(padrão na 26.x)\nbuffer 50–200 ms", CH),
  box("c3", X(2), Y1, W, H, "Part nova\nimutável\num .bin por coluna", CH),
  box("c4", X(3), Y1, W, H, "Merges em\nsegundo plano", CH),
  box("c5", X(4), Y1, W, H, "Part maior\n(disco local)", CH),
  arrow("c1", "c2", X(0) + W, Y1 + H / 2, GAP, 0, CH),
  arrow("c2", "c3", X(1) + W, Y1 + H / 2, GAP, 0, CH),
  arrow("c3", "c4", X(2) + W, Y1 + H / 2, GAP, 0, CH),
  arrow("c4", "c5", X(3) + W, Y1 + H / 2, GAP, 0, CH),
  // INSERT síncrono: direto para a part
  arrow("c1", "c3", X(0) + W / 2, Y1 + H, X(2) + W / 2 - (X(0) + W / 2), 0, CH, {
    points: [[0, 0], [0, 40], [X(2) - X(0), 40], [X(2) - X(0), 0]],
  }),
  text(X(0) + W / 2 + 16, Y1 + H + 48, "async_insert=0: direto, uma part por INSERT", 16, CH.s),
  box("cn", X(0), Y1 + H + 86, 5 * W + 4 * GAP, 56,
    "Por padrão, o servidor agrupa INSERTs pequenos e confirma após o flush do buffer. Cada flush (ou INSERT síncrono) vira uma part.", NOTE,
    { strokeWidth: 1 }),

  // ---------------- InfluxDB 3 Core ----------------
  text(20, Y2 - 112, "InfluxDB 3 Core", 24, IX.s),
  box("i1", X(0), Y2, W, H, "Cliente\nLine Protocol", IX),
  box("i2", X(1), Y2, W, H, "WAL\nflush a cada 1 s", IX),
  box("i3", X(2), Y2, W, H, "Buffer em memória\nApache Arrow\njá consultável", IX, { strokeWidth: 4 }),
  box("i4", X(3), Y2, W, H, "Snapshot\n600 WAL, 1 h\nou 50% da RAM", IX),
  box("i5", X(4), Y2, W, H, "Parquet: 1 arquivo\npor janela de 10 min\n(gen1-duration)", IX),
  box("i6", X(5), Y2, W, H, "Compactação\n(só Enterprise)", GRAY, { strokeStyle: "dashed", strokeColor: GRAY.s }),
  arrow("i1", "i2", X(0) + W, Y2 + H / 2, GAP, 0, IX),
  arrow("i2", "i3", X(1) + W, Y2 + H / 2, GAP, 0, IX),
  arrow("i3", "i4", X(2) + W, Y2 + H / 2, GAP, 0, IX),
  arrow("i4", "i5", X(3) + W, Y2 + H / 2, GAP, 0, IX),
  arrow("i5", "i6", X(4) + W, Y2 + H / 2, GAP, 0, GRAY, { strokeStyle: "dashed" }),
  // confirmação depois do flush do WAL
  arrow("i2", "i1", X(1) + W / 2, Y2, -(X(1) + W / 2 - (X(0) + W / 2)), 0, IX, {
    points: [[0, 0], [0, -36], [-(X(1) - X(0)), -36], [-(X(1) - X(0)), 0]],
    strokeStyle: "dashed",
  }),
  text(X(0) + W / 2 + 16, Y2 - 64, "confirma após o flush", 16, IX.s),

  // consulta: quente na memória, fria no Parquet
  box("q", X(2) + W / 2 + GAP / 2, Y2 + H + 90, W + 40, 64, "SELECT", { s: "#1e1e1e", b: "#ffffff" }),
  arrow("q", "i3", X(2) + W / 2 + GAP / 2 + 40, Y2 + H + 90, -40, -90, { s: "#1e1e1e" }),
  text(X(2) + W / 2 + GAP / 2 + 30, Y2 + H + 26, "dado quente", 16),
  arrow("q", "i5", X(2) + W / 2 + GAP / 2 + W + 40, Y2 + H + 90 + 32, X(4) + W / 2 - (X(2) + W / 2 + GAP / 2 + W + 40), -(90 + 32), { s: "#1e1e1e" }, {
    points: [[0, 0], [X(4) + W / 2 - (X(2) + W / 2 + GAP / 2 + W + 40), 0], [X(4) + W / 2 - (X(2) + W / 2 + GAP / 2 + W + 40), -(90 + 32)]],
  }),
  text(X(4) + W / 2 - 96, Y2 + H + 90, "dado frio", 16),
  box("in", X(0), Y2 + H + 180, 6 * W + 5 * GAP, 82,
    "Por padrão, a escrita é confirmada depois do flush do WAL (no_sync=true confirma antes).\nO dado recente é lido da memória, não do Parquet. No Core ninguém compacta: um arquivo por janela, para sempre.",
    NOTE, { strokeWidth: 1 }),

  // mensagem final
  text(20, Y2 + H + 290,
    "Os dois são colunares e imutáveis no disco. A diferença está em quem agrupa as escritas e onde vive o dado quente.",
    22, "#1e1e1e"),
];
