# Diagramas

Cada imagem do tutorial existe em dois formatos, com o mesmo nome:

- **`.svg`**: a imagem que aparece no README.
- **`.excalidraw`**: a cena editável. Abra em [excalidraw.com](https://excalidraw.com) (menu **Abrir**, ou arraste o arquivo para a página) para editar ou desenhar por cima durante a aula.

Para atualizar uma imagem depois de editar a cena: **Exportar imagem → SVG**, com fundo, e salve por cima do `.svg` de mesmo nome. Salve também a cena (`.excalidraw`), para as duas versões não divergirem.

Paleta: azul (`#1971c2` / `#d0ebff`) para o ClickHouse, roxo (`#6741d9` / `#e5dbff`) para o InfluxDB, amarelo (`#fff9db`) para notas, verde (`#2f9e44` / `#d3f9d8`) e vermelho (`#e03131` / `#ffe3e3`) para resultado bom e ruim, e cinza tracejado (`#868e96`) para o que não existe no InfluxDB 3 Core.

| Arquivo | Seção | Conteúdo |
|---|---|---|
| `01a-dois-colunares` | 1.2 | uma part do ClickHouse × um arquivo Parquet do InfluxDB: os dois são colunares e imutáveis |
| `01b-caminho-da-escrita` | 1.3 | `async_insert` → parts → merges × WAL → buffer → snapshot → Parquet |
| `01c-caminho-da-leitura` | 1.4 | partições, índice esparso e granules × buffer, poda por tempo, limite de arquivos e Last Value Cache |
| `01d-quem-modela` | 1.5 | o mesmo campo novo chegando nos dois: coluna criada × descarte silencioso |
| `01e-cardinalidade` | 1.6 | de 1 mil para 100 mil séries: o que cresce em cada um |
| `01f-escala` | 1.7 | ClickHouse distribuído × InfluxDB 3 Enterprise sobre object store |
| `02a-topologia` | 5.1 | as 3 EC2, portas, Security Group e quem fala com quem |
| `02b-harness` | 5.2 | `bench gen` → payloads → `bench run` / `bench produce` → bancos; CSV, Prometheus e Grafana |
| `03-matriz` | 5.6 | os cinco eixos e os experimentos que os sustentam |

## Gerador

As cenas foram geradas por código, em [`gerador/`](gerador/): uma cena por arquivo em `gerador/scenes/`, montada com a API de skeleton do Excalidraw e exportada pelo próprio Excalidraw num Chrome headless. É útil quando os números dos experimentos mudam:

```bash
cd diagramas/gerador && npm install && node export-all.mjs "$PWD/.."            # todos
node export-all.mjs "$PWD/.." 01c-caminho-da-leitura                              # só um
```

Precisa do `google-chrome` instalado e de acesso a `esm.sh`. As prévias em PNG ficam em `gerador/prev/`. Edições feitas à mão no excalidraw.com se perdem se a cena for regerada; escolha um dos dois caminhos para cada imagem.
