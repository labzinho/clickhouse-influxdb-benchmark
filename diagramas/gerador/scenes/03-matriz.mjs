import { CH, IX, NOTE, WHITE, box, text } from "../lib.mjs";

const els = [text(20, 10, "A matriz de decisão", 32)];
els.push(text(20, 60, "Cada eixo, os experimentos que dão a evidência e para que lado ela costuma apontar.", 19));
els.push(text(20, 106, "InfluxDB 3 Core tende a ganhar quando…", 21, IX.s));
els.push(text(940, 106, "ClickHouse tende a ganhar quando…", 21, CH.s));

const rows = [
  ["Quem modela", "E1 · E4",
    "as fontes mudam sem aviso e ninguém\nquer escrever DDL (schema na escrita)",
    "há quem modele: ORDER BY e codecs levaram\no disco de 18,0 para 10,7 bytes/ponto"],
  ["Padrão de escrita", "E2 · E3",
    "emissores que não fazem lote e aceitam\n~1 s de confirmação (ou no_sync: ~1 ms)",
    "lotes, ou agrupamento no servidor:\nasync_insert (padrão) confirma em ~120 ms"],
  ["Padrão de leitura", "E6 · E7 · E8 · E9",
    "estado atual e janelas recentes:\nLast Value Cache e buffer em memória",
    "histórico longo e analítico: 30 dias em 0,4 s,\nJOINs, window functions"],
  ["Armazenamento", "E1 · X2",
    "o dado precisa ficar aberto: Parquet num\nobject store, legível por DuckDB e Spark",
    "desempenho em disco local, com formato\npróprio (MergeTree) e merges"],
  ["Edição e licença", "E8 · E10",
    "o Core basta: dado recente, um nó\n(sem compactação nem DELETE de linhas)",
    "histórico longo e completo em open source;\nTTL, DROP PARTITION e DELETE"],
];
rows.forEach(([eixo, exps, l, r], i) => {
  const y = 146 + i * 112;
  els.push(box(null, 20, y, 560, 96, l, IX, { fontSize: 17 }));
  els.push(box(null, 600, y, 320, 96, `${eixo}\n${exps}`, WHITE, { fontSize: 19 }));
  els.push(box(null, 940, y, 560, 96, r, CH, { fontSize: 17 }));
});
els.push(box(null, 20, 720, 1480, 92,
  "A resposta à pergunta do início: sim, o ClickHouse substitui o InfluxDB em muitos casos, e o \"Parquet é lento\" não se sustenta.\n" +
  "A escolha não é \"qual é mais rápido\": é qual trade-off o seu caso de uso quer pagar, em cada um dos cinco eixos.", NOTE, { fontSize: 18, strokeWidth: 1 }));

export default els;
