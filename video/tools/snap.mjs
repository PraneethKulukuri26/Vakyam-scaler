// node tools/snap.mjs <html> <out.jpg> <w> <h>
import { chromium } from "playwright-core";
import path from "node:path";
import { pathToFileURL } from "node:url";
const [html, out, w, h] = process.argv.slice(2);
const b = await chromium.launch({ executablePath: path.join(process.env.LOCALAPPDATA, "ms-playwright/chromium-1228/chrome-win64/chrome.exe") });
const p = await b.newPage({ viewport: { width: +w, height: +h } });
await p.goto(pathToFileURL(path.resolve(html)).href, { waitUntil: "networkidle" });
await p.evaluate(() => document.fonts.ready);
await p.screenshot({ path: out, type: "jpeg", quality: 88 });
await b.close();
