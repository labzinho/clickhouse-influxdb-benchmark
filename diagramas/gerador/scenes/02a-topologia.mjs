import { CH, IX, GRAY, NOTE, WHITE, box, frame, arr, text } from "../lib.mjs";

const AWS = { s: "#495057", b: "transparent" };
const SG = { s: "#e8590c", b: "transparent" };
const HUB = { s: "#495057", b: "#f8f9fa" };
const els = [text(20, 10, "O ambiente: três máquinas", 32)];

els.push(box("al", 20, 190, 220, 80, "Aluno\n(navegador)", WHITE));
els.push(text(20, 282, "portas 8080 (IDE)\ne 3000 (Grafana)", 16, "#495057"));
els.push(box("cs", 20, 430, 220, 80, "AWS CloudShell\nlaunch-lab.sh", WHITE, { fontSize: 17 }));
els.push(arr(240, 470, 300, 470, AWS, { strokeStyle: "dashed" }));
els.push(text(20, 522, "cria as 3 EC2: primeiro\nos bancos, depois o hub,\nque recebe os IPs privados", 15, "#495057"));

els.push(...frame(300, 70, 1180, 650, "AWS us-east-1 · VPC padrão · mesma subnet e mesma AZ", AWS));
els.push(...frame(330, 112, 1120, 588, "Security Group do lab: tráfego livre entre as três (regra autorreferenciada)", SG, { titleSize: 16 }));

// hub
els.push(...frame(360, 160, 420, 500, "lab-bench-hub (r5.large)", HUB, { titleSize: 17 }));
const hub = [["code-server  :8080", WHITE], ["Grafana  :3000", WHITE], ["Prometheus  :9090", WHITE],
  ["harness bench (Python)", NOTE], ["nginx nulo  :8099  (E0)", { s: GRAY.s, b: GRAY.b }]];
hub.forEach(([t, c], i) => els.push(box(`h${i}`, 380, 206 + i * 86, 380, 64, t, c, { fontSize: 17 })));
els.push(arr(240, 230, 380, 238, WHITE, { start: { id: "al" }, end: { id: "h0" } }));

// bancos
els.push(...frame(880, 160, 540, 220, "lab-bench-clickhouse (r5.large)", CH, { titleSize: 17 }));
els.push(box("ch", 900, 210, 310, 84, "clickhouse-server\n:8123 HTTP · :9000 nativo", CH, { fontSize: 17 }));
els.push(box("ne1", 1230, 210, 170, 84, "node_exporter\n:9100", GRAY, { fontSize: 16 }));
els.push(...frame(880, 440, 540, 220, "lab-bench-influxdb (r5.large)", IX, { titleSize: 17 }));
els.push(box("ix", 900, 490, 310, 84, "influxdb3 serve (Core)\n:8181 HTTP", IX, { fontSize: 17 }));
els.push(box("ne2", 1230, 490, 170, 84, "node_exporter\n:9100", GRAY, { fontSize: 16 }));

// harness → bancos (IP privado)
els.push(arr(760, 452, 900, 270, CH, { start: { id: "h3" }, end: { id: "ch" } }));
els.push(arr(760, 470, 900, 540, IX, { start: { id: "h3" }, end: { id: "ix" } }));
els.push(text(788, 436, "HTTP pelo\nIP privado", 14, "#495057"));
// node_exporter: raspado pelo Prometheus do hub
els.push(text(1232, 302, "raspado pelo\nPrometheus do hub", 14, GRAY.s));
els.push(text(1232, 582, "raspado pelo\nPrometheus do hub", 14, GRAY.s));

els.push(box(null, 20, 750, 1460, 92,
  "Cada banco roda com a configuração padrão e tem a máquina inteira para si; o node_exporter mostra a CPU e a RAM do servidor sem\n" +
  "a concorrência do outro banco. Os IPs privados não mudam ao parar e ligar: o hub sempre acha os bancos (só o IP público do hub muda).\n" +
  "Custo: ~US$ 0,38/h pelas três (no ensaio completo do roteiro: ~US$ 0,45 em 1 h 12 min).", NOTE, { fontSize: 17, strokeWidth: 1 }));

export default els;
