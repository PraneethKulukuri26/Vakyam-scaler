// Drive the real Vakyam app in a phone viewport and record it frame-accurately.
// Usage: node tools/capture.mjs <take>   (run from video/)
// Each take gets its own Chromium with a fake microphone that plays a WAV file,
// so the app records real audio and runs real Sarvam STT + Gemini analysis.
import { chromium } from "playwright-core";
import fs from "node:fs";
import path from "node:path";

const ROOT = process.cwd();
const APP = process.env.VAKYAM_URL || "http://localhost:3500";
const CHROME = path.join(process.env.LOCALAPPDATA, "ms-playwright/chromium-1228/chrome-win64/chrome.exe");
const acct = JSON.parse(fs.readFileSync("tools/demo-account.json", "utf8"));
const take = process.argv[2];

const TAKES = {
  // Hero: open credit book, speak Telugu credit + payment, show balances update.
  hero: { mic: "audio/mic_h01.wav", run: heroTake },
  // Clarify: amount missing -> app asks -> answer 60.
  clarify: { mic: "audio/mic_h02.wav", run: clarifyTake },
  // Share: open Ramu, share statement, then customer view of the public link.
  share: { mic: null, run: shareTake },
  // Montage: Hindi shopping list by voice.
  list: { mic: "audio/mic_s03.wav", run: listTake },
  // Montage: household survey form filled by a Telugu answer.
  form: { mic: "audio/mic_s04.wav", run: formTake },
  // Instant survey forms: describe a form by voice -> draft -> review.
  formvoice: { mic: "audio/mic_s05.wav", run: formVoiceTake },
  // Instant survey forms: photo of a paper form -> draft -> review.
  formphoto: { mic: null, run: formPhotoTake },
};

async function openNewForm(page, mark) {
  await page.goto(`${APP}/workspace/${acct.workspace_id}`, { waitUntil: "networkidle" });
  await sleep(800);
  await page.getByRole("button", { name: /^Create/ }).click();
  const speak = page.getByRole("button", { name: /Say what the form should ask/i });
  await speak.waitFor({ timeout: 15_000 });
  await speak.scrollIntoViewIfNeeded();
  await sleep(1500);
  mark("new_form");
  return speak;
}

async function reviewAndHold(page, mark) {
  await page.getByText(/Check the form/i).first().waitFor({ timeout: 60_000 });
  await sleep(2500);
  mark("review");
  await page.mouse.move(195, 500);
  await page.mouse.wheel(0, 380);
  await sleep(2200);
  await page.mouse.wheel(0, 380);
  await sleep(2200);
  mark("end");
}

async function formVoiceTake({ page, mark }) {
  const speak = await openNewForm(page, mark);
  await speak.click();
  mark("speak_start");
  await sleep((1.5 + 9.89 + 0.7) * 1000);
  await page.getByRole("button", { name: /Listening/i }).first().click();
  mark("speak_stop");
  await waitIdle(page, /Making your form/i, 180_000);
  mark("made");
  await reviewAndHold(page, mark);
}

async function formPhotoTake({ page, mark }) {
  await openNewForm(page, mark);
  await page.locator('input[type=file][accept^="image"]').setInputFiles(path.join(ROOT, "assets/paper-form.jpg"));
  mark("uploaded");
  await waitIdle(page, /Reading your form/i, 180_000);
  mark("read");
  await reviewAndHold(page, mark);
}

async function waitIdle(page, busyText, timeout = 150_000) {
  await page.getByText(busyText).first().waitFor({ timeout: 8_000 }).catch(() => {});
  await page.getByText(busyText).first().waitFor({ state: "hidden", timeout });
}

async function listTake({ page, mark }) {
  await page.goto(`${APP}/workspace/${acct.workspace_id}`, { waitUntil: "networkidle" });
  await sleep(1000);
  mark("workspace");
  await page.getByRole("button", { name: /^Speak$/ }).last().click();
  const tap = dialog(page).getByRole("button", { name: /Tap (and|to) speak/i }).first();
  await tap.waitFor({ timeout: 15_000 });
  await sleep(900);
  await tap.click();
  mark("speak_start");
  await sleep((1.5 + 3.72 + 0.7) * 1000);
  await dialog(page).getByRole("button", { name: /Tap to stop/i }).first().click();
  mark("speak_stop");
  await waitIdle(page, /Understanding your voice/i);
  mark("result");
  await sleep(4500);
  mark("end");
}

async function formTake({ page, mark }) {
  await page.goto(`${APP}/workspace/${acct.workspace_id}`, { waitUntil: "networkidle" });
  await sleep(800);
  await page.getByRole("button", { name: /^Create/ }).click();
  await page.getByText(/Household survey/i).first().click();
  const speak = page.getByRole("button", { name: /Tell me about it|^Speak$/i }).last();
  await speak.waitFor({ timeout: 20_000 });
  await sleep(1500);
  mark("form_open");
  await speak.click();
  mark("speak_start");
  await sleep((1.5 + 9.43 + 0.7) * 1000);
  await page.getByRole("button", { name: /Tap to stop/i }).last().click();
  mark("speak_stop");
  await waitIdle(page, /Understanding your voice|Writing it down|Filling/i);
  mark("result");
  await sleep(2500);
  await page.mouse.wheel(0, 500);
  await sleep(2500);
  mark("end");
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  const cfg = TAKES[take];
  if (!cfg) throw new Error(`unknown take ${take}; use ${Object.keys(TAKES).join("|")}`);
  const outDir = path.join(ROOT, "capture", take);
  fs.rmSync(outDir, { recursive: true, force: true });
  fs.mkdirSync(outDir, { recursive: true });

  const args = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"];
  if (cfg.mic) args.push(`--use-file-for-fake-audio-capture=${path.join(ROOT, cfg.mic).replaceAll("\\", "/")}%noloop`);
  const browser = await chromium.launch({ executablePath: CHROME, headless: true, args });
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: false,
    permissions: ["microphone"],
    locale: "en-IN",
  });
  await context.addInitScript(([key, token]) => {
    localStorage.setItem(key, token);
    // Visible tap ripple so viewers can follow interactions.
    const css = `.vk-tap{position:fixed;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;
      background:rgba(255,255,255,.55);border:3px solid rgba(122,30,30,.55);pointer-events:none;z-index:2147483647;
      animation:vk-tap .55s ease-out forwards}@keyframes vk-tap{from{transform:scale(.4);opacity:1}to{transform:scale(1.4);opacity:0}}
      ::-webkit-scrollbar{display:none}`;
    addEventListener("DOMContentLoaded", () => {
      const s = document.createElement("style"); s.textContent = css; document.head.appendChild(s);
    });
    addEventListener("pointerdown", (e) => {
      const d = document.createElement("div"); d.className = "vk-tap";
      d.style.left = e.clientX + "px"; d.style.top = e.clientY + "px";
      document.body.appendChild(d); setTimeout(() => d.remove(), 700);
    }, true);
  }, ["vakyam_access_token_v1", acct.token]);

  const page = await context.newPage();
  const rec = await startRecording(page, outDir);
  const marks = [];
  const mark = (name) => { marks.push({ name, t: (Date.now() - rec.t0) / 1000 }); console.log(`[${take}] ${name} @${marks.at(-1).t.toFixed(2)}s`); };
  try {
    await cfg.run({ page, context, mark, rec, outDir });
  } finally {
    await rec.stop();
    fs.writeFileSync(path.join(outDir, "marks.json"), JSON.stringify(marks, null, 1));
    await browser.close();
  }
}

// CDP screencast: device-pixel JPEG frames with wall-clock timestamps.
async function startRecording(page, outDir) {
  const cdp = await page.context().newCDPSession(page);
  const frames = [];
  let n = 0;
  const t0 = Date.now();
  cdp.on("Page.screencastFrame", async (f) => {
    const file = `f${String(n++).padStart(5, "0")}.jpg`;
    fs.writeFileSync(path.join(outDir, file), Buffer.from(f.data, "base64"));
    frames.push({ file, t: (Date.now() - t0) / 1000 });
    cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {});
  });
  const opts = { format: "jpeg", quality: 90, maxWidth: 780, maxHeight: 1688, everyNthFrame: 1 };
  await cdp.send("Page.startScreencast", opts);
  // Screencast stops on cross-document navigation; restart it.
  page.on("load", () => cdp.send("Page.startScreencast", opts).catch(() => {}));
  // Keep a heartbeat repaint so static screens still produce frames.
  const hb = setInterval(() => page.evaluate(() => { document.documentElement.style.outlineColor = `rgba(0,0,0,${Math.random() / 1000})`; }).catch(() => {}), 100);
  return {
    t0,
    // Fallback capture (e.g. after navigation): plain screenshots for N seconds.
    async shots(seconds) {
      const end = Date.now() + seconds * 1000;
      while (Date.now() < end) {
        const file = `f${String(n++).padStart(5, "0")}.jpg`;
        await page.screenshot({ path: path.join(outDir, file), type: "jpeg", quality: 90 });
        frames.push({ file, t: (Date.now() - t0) / 1000 });
      }
    },
    async stop() {
      clearInterval(hb);
      await cdp.send("Page.stopScreencast").catch(() => {});
      fs.writeFileSync(path.join(outDir, "frames.json"), JSON.stringify(frames));
      console.log(`[${take}] ${frames.length} frames, ${((Date.now() - t0) / 1000).toFixed(1)}s`);
    },
  };
}

const dialog = (page) => page.getByRole("dialog");

async function openCreditBook(page, mark) {
  await page.goto(`${APP}/workspace/${acct.workspace_id}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /Credit book/i }).first().waitFor();
  await sleep(1200);
  mark("workspace");
  await page.getByRole("button", { name: /Credit book/i }).first().click();
  await dialog(page).getByRole("button", { name: /^Speak$/ }).waitFor();
  await sleep(1500);
  mark("sheet_open");
}

async function speakAndWait(page, mark, micSeconds) {
  const btn = dialog(page).getByRole("button", { name: /^Speak$|Listening/ });
  await btn.click();
  mark("speak_start");
  await sleep(micSeconds * 1000);
  await dialog(page).getByRole("button", { name: /Listening/ }).click();
  mark("speak_stop");
  // "Writing it down…" while STT + LLM run; wait for the Speak label to return.
  await dialog(page).getByRole("button", { name: /^Speak$/ }).waitFor({ timeout: 150_000 });
  mark("result");
}

async function heroTake({ page, mark }) {
  await openCreditBook(page, mark);
  await speakAndWait(page, mark, 8.0);
  await sleep(3500);
  await dialog(page).evaluate((el) => el.querySelector("[class*=overflow-y-auto]")?.scrollBy({ top: 420, behavior: "smooth" }));
  await sleep(2500);
  mark("end");
}

async function clarifyTake({ page, mark }) {
  await openCreditBook(page, mark);
  await speakAndWait(page, mark, 3.9);
  const amount = dialog(page).getByPlaceholder(/amount/i).first();
  await amount.waitFor({ timeout: 20_000 });
  await sleep(2200);
  mark("question");
  await amount.click();
  await amount.pressSequentially("60", { delay: 180 });
  await sleep(700);
  await dialog(page).getByRole("button", { name: /^Answer$/ }).click();
  mark("answered");
  await dialog(page).getByRole("button", { name: /^Undo$/ }).first().waitFor({ timeout: 60_000 }).catch(() => {});
  await sleep(3500);
  mark("end");
}

async function shareTake({ page, mark, rec }) {
  await openCreditBook(page, mark);
  await dialog(page).getByRole("button", { name: /Ramu/ }).first().click();
  await dialog(page).getByText(/Share details/i).first().waitFor({ timeout: 20_000 });
  await sleep(2000);
  mark("customer");
  await dialog(page).getByRole("button", { name: /Share details/i }).first().click();
  await sleep(2500);
  mark("share_sheet");
  // Customer's view of the public statement link.
  const ws = acct.workspace_id;
  const book = await page.evaluate(async ([ws, t]) => {
    const h = { Authorization: "Bearer " + t };
    const b = await fetch(`/api/v1/workspaces/${ws}/khata`, { headers: h }).then((r) => r.json());
    const c = b.data.customers.find((x) => /ramu/i.test(x.name));
    const l = await fetch(`/api/v1/workspaces/${ws}/khata/customers/${c.customer_id}/share-link`, { method: "POST", headers: h }).then((r) => r.json());
    return l;
  }, [ws, acct.token]);
  fs.writeFileSync("capture/share/link.json", JSON.stringify(book, null, 1));
  const tok = book?.data?.token || book?.data?.link?.token || JSON.stringify(book).match(/"token":"([^"]+)"/)?.[1];
  if (tok) {
    await page.goto(`${APP}/k/${tok}`, { waitUntil: "networkidle" });
    mark("public_view");
    await rec.shots(4.5);
  }
  mark("end");
}

main().catch((e) => { console.error(e); process.exit(1); });
