import { CH, IX, NOTE, OK, BAD, WHITE, box, arr, text } from "../lib.mjs";

const els = [text(20, 10, "Quem modela? O firmware mudou", 32)];
els.push(box("in", 250, 70, 1000, 112,
  "O firmware novo passou a mandar a tag firmware e o field pressao:\n" +
  "telemetria,device_id=dev-00007,firmware=2.1,... temperatura=22.5,pressao=1013.2\n" +
  "... e um device com defeito manda temperatura=\"erro\"", WHITE, { fontSize: 17 }));

const L = 20, R = 780, W = 700;
els.push(text(L, 220, "InfluxDB 3: o schema nasce da escrita", 22, IX.s));
els.push(text(R, 220, "ClickHouse: o schema vem antes (DDL)", 22, CH.s));
els.push(arr(560, 182, 370, 214, IX));
els.push(arr(940, 182, 1130, 214, CH));

els.push(box(null, L, 262, W, 86, "firmware e pressao viram colunas novas,\nsozinhas, já na primeira escrita", OK, { fontSize: 17 }));
els.push(box(null, L, 368, W, 86, "temperatura=\"erro\": só essa linha é rejeitada,\ncom mensagem clara; o resto do lote é gravado", OK, { fontSize: 17 }));
els.push(box(null, L, 474, W, 86, "o outro lado da moeda: um erro de digitação também vira coluna\n(temperatrua=22.5 cria uma coluna nova, e ninguém percebe)", NOTE, { fontSize: 17, strokeWidth: 1 }));

els.push(box(null, R, 262, W, 86, "padrão (input_format_skip_unknown_fields=1):\naceita e DESCARTA firmware e pressao, em silêncio", BAD, { fontSize: 17 }));
els.push(box(null, R, 368, W, 86, "temperatura=\"erro\": o lote INTEIRO é recusado\n(com skip_unknown_fields=0, o campo novo também)", BAD, { fontSize: 17 }));
els.push(box(null, R, 474, W, 86, "correção: ALTER TABLE ... ADD COLUMN (ou tipo JSON)\nem troca: tipos, ORDER BY e codecs sob controle do modelador", OK, { fontSize: 17 }));

els.push(text(L, 600, "Flexibilidade × contrato. O InfluxDB aceita o que chega; o ClickHouse só guarda o que foi combinado.", 21));
els.push(text(L, 632, "O pior dos mundos é o descarte silencioso, e no ClickHouse 26.10 ele é o padrão para campos desconhecidos.", 21));

export default els;
