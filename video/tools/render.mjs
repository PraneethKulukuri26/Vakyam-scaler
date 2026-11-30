// Render the composition page to stills or a full 30 fps frame sequence.
// node tools/render.mjs stills 1 5 12 ...     -> out/still_<t>.png
// node tools/render.mjs frames [start] [end]  -> frames/f00000.jpg ... (30 fps)
import { chromium } from "playwright-core";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const CHROME = path.join(process.env.LOCALAPPDATA, "ms-playwright/chromium-1228/chrome-win64/chrome.exe");
const FPS = 30;
const [mode, ...rest] = process.argv.slice(2);

const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ["--allow-file-access-from-files", "--disable-web-security"] });
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
page.on("console", (m) => { if (m.type() === "error") console.log("page:", m.text()); });
page.on("pageerror", (e) => console.log("pageerror:", e.message));
await page.goto(pathToFileURL(path.resolve("scenes/index.html")).href, { waitUntil: "networkidle" });
await page.evaluate(() => document.fonts.ready);
// Fail loudly if any web font is missing (avoids silent serif fallback in the render).
const missing = await page.evaluate(async () => {
  const need = ["800 40px Mukta", "700 40px Inter", "500 40px Inter", "700 40px 'Noto Sans Devanagari'", "700 40px 'Noto Sans Telugu'", "400 40px Kalam", "500 30px 'JetBrains Mono'"];
  await Promise.all(need.map((f) => document.fonts.load(f, "Aaअఆ")));
  return need.filter((f) => !document.fonts.check(f, "Aa"));
});
if (missing.length) { console.error("Missing fonts:", missing); process.exit(2); }
const duration = await page.evaluate(() => window.DURATION);

if (mode === "stills") {
  for (const s of rest) {
    const t = Number(s);
    await page.evaluate((t) => window.renderFrame(t), t);
    await page.screenshot({ path: `out/still_${String(t).padStart(5, "0")}.png` });
    console.log("still", t);
  }
} else if (mode === "timeline") {
  console.log(JSON.stringify(await page.evaluate(() => window.TIMELINE)));
} else {
  const start = Number(rest[0] ?? 0), end = Number(rest[1] ?? duration);
  fs.mkdirSync("frames", { recursive: true });
  const n0 = Math.round(start * FPS), n1 = Math.round(end * FPS);
  const t0 = Date.now();
  for (let n = n0; n < n1; n++) {
    await page.evaluate((t) => window.renderFrame(t), n / FPS);
    await page.screenshot({ path: `frames/f${String(n).padStart(5, "0")}.jpg`, type: "jpeg", quality: 92 });
    if (n % 150 === 0) console.log(`frame ${n}/${n1} (${((Date.now() - t0) / 1000).toFixed(0)}s)`);
  }
  console.log("done", n1 - n0, "frames");
}
await browser.close();
