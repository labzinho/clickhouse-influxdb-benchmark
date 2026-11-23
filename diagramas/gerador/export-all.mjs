// node export-all.mjs <dir_saida> [nome ...]  → <nome>.svg + <nome>.excalidraw (+ prev/<nome>.png)
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import { execFileSync } from "node:child_process";

const OUT = process.argv[2];
let names = process.argv.slice(3);
if (!names.length) names = fs.readdirSync("scenes").filter((f) => f.endsWith(".mjs")).map((f) => f.slice(0, -4)).sort();
fs.mkdirSync("prev", { recursive: true });
const scenes = {};
for (const nm of names) scenes[nm] = (await import(`./scenes/${nm}.mjs?${Date.now()}`)).default;

const browser = await puppeteer.launch({ executablePath: "/usr/bin/google-chrome", headless: true, args: ["--no-sandbox"] });
const page = await browser.newPage();
page.on("pageerror", (e) => console.log("[pageerror]", e.message));
await page.goto("about:blank");
await page.evaluate(async () => {
  window.EXCALIDRAW_ASSET_PATH = "https://esm.sh/@excalidraw/excalidraw@0.18.1/dist/prod/";
  window.EX = await import("https://esm.sh/@excalidraw/excalidraw@0.18.1?deps=react@19.1.0,react-dom@19.1.0");
});
for (const [nm, els] of Object.entries(scenes)) {
  const res = await page.evaluate(async (els) => {
    const elements = EX.convertToExcalidrawElements(els, { regenerateIds: false });
    const appState = { viewBackgroundColor: "#ffffff", exportBackground: true, exportWithDarkMode: false, gridSize: 20 };
    const svg = await EX.exportToSvg({ elements, appState, files: null, exportPadding: 24 });
    return { svg: svg.outerHTML, scene: EX.serializeAsJSON(elements, appState, {}, "local"),
             w: svg.getAttribute("width"), h: svg.getAttribute("height") };
  }, els);
  fs.writeFileSync(`${OUT}/${nm}.svg`, res.svg);
  fs.writeFileSync(`${OUT}/${nm}.excalidraw`, res.scene);
  const w = Math.ceil(+res.w), h = Math.ceil(+res.h);
  execFileSync("google-chrome", ["--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
    `--screenshot=${process.cwd()}/prev/${nm}.png`, `--window-size=${w},${h}`, `file://${OUT}/${nm}.svg`], { stdio: "ignore" });
  console.log("ok", nm, `${w}x${h}`);
}
await browser.close();
