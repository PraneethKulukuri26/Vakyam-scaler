// Build pitch/Vakyam-Pitch-Deck.pdf from deck.html (text stays selectable/extractable).
// Run from repo root:  node pitch/build.mjs
import { chromium } from "../video/tools/node_modules/playwright-core/index.mjs";
import path from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const CHROME = path.join(process.env.LOCALAPPDATA, "ms-playwright/chromium-1228/chrome-win64/chrome.exe");
const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ["--allow-file-access-from-files"] });
const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
await page.goto(pathToFileURL(path.join(here, "deck.html")).href, { waitUntil: "networkidle" });
await page.evaluate(() => document.fonts.ready);
const overflow = await page.evaluate(() => [...document.querySelectorAll(".slide")].map((s, i) => {
  const r = s.getBoundingClientRect();
  const bottom = Math.max(...[...s.querySelectorAll("*")].filter((e) => !e.closest(".foot")).map((e) => e.getBoundingClientRect().bottom));
  return bottom - r.top > 700 ? `slide ${i + 1} content bottom ${Math.round(bottom - r.top)}px` : null;
}).filter(Boolean));
if (overflow.length) console.log("OVERFLOW:", overflow.join("; "));
await page.pdf({ path: path.join(here, "Vakyam-Pitch-Deck.pdf"), width: "1280px", height: "720px", printBackground: true, preferCSSPageSize: true });
await browser.close();
console.log("wrote pitch/Vakyam-Pitch-Deck.pdf");
