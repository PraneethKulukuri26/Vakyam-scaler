"""One-off patch: make the v2 composition narration-driven (no dead air). Run from video/."""
import json

p = "scenes/index.src.html"
s = open(p, encoding="utf-8").read()
durs = json.load(open("audio/durations.json"))
D = {k: round(v, 3) for k, v in durs.items() if k[0] in "vh"}

# ---- timeline block (D .. CLIPS) ----
a = s.index("const D = {"); b = s.index("const TAKE =")
new_tl = """const D = __DURS__;
// Every cue is derived from the measured voice durations so there is never dead air.
const T = {}, NARR = {};
T.s1 = 0; NARR.v01 = 0.4;
T.s2 = NARR.v01 + D.v01 + 0.25; NARR.v02 = T.s2 + 0.15;
T.s3 = NARR.v02 + D.v02 + 0.25; NARR.v03 = T.s3 + 0.15;
T.s4 = NARR.v03 + D.v03 + 0.25; NARR.v04 = T.s4 + 0.25;
// Hero: hold workspace, real time through the speech, 2x through processing, real time after.
const HERO0 = Math.max(T.s4 + 0.4, NARR.v04 + D.v04 + 0.25 - 3.19);
const HSTOP = HERO0 + (12.85 - 2.2), HRES = HSTOP + (18.75 - 12.85) / 2;
const hv = (src) => src <= 12.85 ? HERO0 + (src - 2.2) : src <= 18.75 ? HSTOP + (src - 12.85) / 2 : HRES + (src - 18.75);
const H01 = hv(4.79) + 0.6;
NARR.v05 = Math.max(H01 + D.h01 + 0.3, HRES - 0.7 * D.v05);
T.s5 = Math.max(NARR.v05 + D.v05 + 0.3, HRES + 2.0);
// Clarify: speech real time, wait compressed so the question lands on "It asks."
const H02 = T.s5 + (4.34 - 4.0) + 0.6;
NARR.v06 = H02 + D.h02 + 0.3;
const Q = Math.max(T.s5 + 5.4, NARR.v06 + 0.42 * D.v06);
T.s6 = Math.max(NARR.v06 + D.v06 + 0.35, Q + 5.4);
NARR.v07 = T.s6 + 0.3; T.s7 = Math.max(NARR.v07 + D.v07 + 0.3, T.s6 + 7.0);
NARR.v08 = T.s7 + 0.3; T.s8 = NARR.v08 + D.v08 + 0.3;
NARR.v09 = T.s8 + 0.3; NARR.v10 = NARR.v09 + D.v09 + 0.3;
const P = NARR.v10 + 1.3;                    // paper photo flies into the phone
NARR.v11 = NARR.v10 + D.v10 + 0.3; T.s9 = NARR.v11 + D.v11 + 0.4;
NARR.v12 = T.s9 + 0.3; T.s10 = NARR.v12 + D.v12 + 0.35;
NARR.v13 = T.s10 + 0.3; T.end = NARR.v13 + D.v13 + 1.8;
const CLIPS = {
  hero:     [[T.s4, 2.2, HERO0, 2.2], [HERO0, 2.2, HSTOP, 12.85], [HSTOP, 12.85, HRES, 18.75], [HRES, 18.75, HRES + 6.0, 24.75]],
  clarify:  [[T.s5, 4.0, T.s5 + 4.6, 8.6], [T.s5 + 4.6, 8.6, Q, 14.2], [Q, 14.2, Q + 5.4, 19.6]],
  shareA:   [[T.s6, 5.4, T.s6 + 3.4, 8.8]],
  shareB:   [[T.s6 + 4.8, 9.5, T.s6 + 9.3, 13.98]],
  list:     [[T.s7, 8.9, T.s7 + 5.6, 14.5]],
  form:     [[T.s7 + 0.9, 36.9, T.s7 + 6.6, 42.5]],
  fvoice:   [[T.s8, 4.6, T.s8 + 0.5, 5.2], [T.s8 + 0.5, 5.2, T.s8 + 2.6, 17.3], [T.s8 + 2.6, 66.9, T.s8 + 2.8, 69.0], [T.s8 + 2.8, 69.0, P, Math.min(73.8, 69.0 + (P - T.s8 - 2.8))]],
  fphoto:   [[P, 3.95, P + 1.6, 41.8], [P + 1.6, 43.0, NARR.v11, Math.min(48.7, 43.0 + (NARR.v11 - P - 1.6))]],
  form2:    [[NARR.v11 - 0.1, 37.4, T.s9 + 0.4, Math.min(42.5, 37.4 + (T.s9 + 0.5 - NARR.v11))]],
};
// video time at which a clip reaches a given source time (for overlays)
function videoAt(clip, src) {
  for (const [v0, s0, v1, s1] of CLIPS[clip]) if (s1 !== s0 && src >= Math.min(s0, s1) && src <= Math.max(s0, s1)) return lerp(v0, v1, (src - s0) / (s1 - s0));
  return CLIPS[clip].at(-1)[2];
}
""".replace("__DURS__", json.dumps(D))
s = s[:a] + new_tl + s[b:]

# ---- drop old NARR, re-point SPEECH ----
a = s.index("const NARR = { v01:"); b = s.index("const SPEECH = {")
s = s[:a] + s[b:]
s = s.replace("h01: { at: hv(4.79) + 0.6,", "h01: { at: H01,").replace("h02: { at: CV(4.34) + 0.6,", "h02: { at: H02,")

def rep(a, b):
    global s
    assert a in s, a[:70]
    s = s.replace(a, b)

rep("const L = T.s3 + 2.5;", "const L = NARR.v03 + 0.36 * D.v03;")
rep('<span class="dot"></span>Real app · real time · uncut', '<span class="dot"></span>Real app · live recording')
rep("""      const tv0 = hv(12.85), tv1 = hv(18.75);
      set("timer", { x: 1505, y: 300, o: win(t, tv0 - .1, tv1 + 1.2, .25, .4) });
      $("timer").textContent = `⏱ ${clamp(t - tv0, 0, tv1 - tv0).toFixed(1)} s`;""",
"""      const tv0 = HSTOP, tv1 = HRES;
      set("timer", { x: 1505, y: 300, o: win(t, tv0 - .1, tv1 + 1.2, .25, .4) });
      $("timer").textContent = `⏱ ${clamp(srcTime("hero", t) - 12.85, 0, 5.9).toFixed(1)} s real`;
      $("skipChip").textContent = "⏩ 2×"; set("skipChip", { x: 1505, y: 230, o: win(t, HSTOP, HRES, .2, .3) });""")
rep("""      set("skipChip", { x: 1440, y: 330, o: win(t, T.s5 + 4.6, T.s5 + 7.4, .2, .3) });
      const q = CV(14.2) + .3; slideIn("co4", t, q, 1440, 440, CV(17.6));
      const a = CV(17.9); slideIn("co5", t, a, 1440, 440, T.s6);""",
"""      $("skipChip").textContent = "⏩ sped up"; set("skipChip", { x: 1440, y: 330, o: win(t, T.s5 + 4.6, Q, .2, .3) });
      slideIn("co4", t, Q + .3, 1440, 440, videoAt("clarify", 17.6));
      slideIn("co5", t, videoAt("clarify", 17.9), 1440, 440, T.s6);""")

a = s.index("      // S8 instant survey forms"); b = s.index("    }\n  }\n\n  // S9")
s = s[:a] + """      // S8 instant survey forms
      set("side8", { x: 0, y: 0, o: win(t, T.s8 + .1, T.s9, .5, .4) });
      $("f1").classList.toggle("on", t >= NARR.v09 + 1.0); $("f2").classList.toggle("on", t >= NARR.v10 + .5);
      $("f3").classList.toggle("on", t >= NARR.v10 + .7 * D.v10); $("f4").classList.toggle("on", t >= NARR.v11 + .3);
      const C2 = NARR.v11 - 0.1;
      const clip = t < P ? "fvoice" : t < C2 ? "fphoto" : "form2";
      const enter = easeOut(prog(t, T.s8 - .1, T.s8 + .6));
      const bump = Math.max(...[P, C2].map((tr) => 1 - clamp(Math.abs(t - tr) / 0.25)));
      phone("phA", "imgA", clip, t, { cx: 1180, cy: 560 + 100 * (1 - enter), o: enter * (1 - .85 * bump) });
      $("capA").innerHTML = "";
      $("skipChip").textContent = "⏩ sped up";
      set("skipChip", { x: 1440, y: 330, o: Math.max(win(t, T.s8 + .5, T.s8 + 2.8, .2, .3), win(t, P, P + 1.6, .2, .3)) });
      slideIn("co6", t, T.s8 + 3.0, 1440, 430, P - .1);
      const pIn = easeOut(prog(t, NARR.v10 + .1, NARR.v10 + .6)), pFly = easeInOut(prog(t, P - .1, P + .9));
      set("paper", { x: lerp(1460, 920, pFly), y: lerp(300, 330, pFly), s: lerp(.9 + .1 * pIn, .25, pFly), r: lerp(4, 0, pFly), o: pIn * (1 - prog(t, P + .6, P + 1.0)) });
      slideIn("co7", t, P + 1.8, 1440, 430, C2);
      slideIn("fmt1", t, NARR.v10 + .7 * D.v10, 1450, 640, C2);
      slideIn("fmt2", t, NARR.v10 + .7 * D.v10 + .4, 1450, 740, C2);
      slideIn("co8", t, NARR.v11 + .6, 1440, 430, T.s9);
""" + s[b:]

rep('const nodes = [["nVoice", -.2], ["nCore", .4], ["nStt", 2.4], ["nLlm", 4.6], ["nVal", 6.4], ["nOut", 8.0], ["aStt", 10.0], ["aLlm", 10.4]];',
    'const k = D.v12 / 14.6;\n    const nodes = [["nVoice", -.2], ["nCore", .4], ["nStt", 2.4 * k], ["nLlm", 4.6 * k], ["nVal", 6.4 * k], ["nOut", 8.0 * k], ["aStt", 10.0 * k], ["aLlm", 10.4 * k]];')
rep("wire(400, 410, 640, 410, .2) + wire(635, 480, 635, 600, 2.2) + wire(995, 480, 995, 600, 4.4) + wire(1355, 480, 1355, 600, 6.2) + wire(1280, 410, 1530, 410, 7.8)",
    "wire(400, 410, 640, 410, .2) + wire(635, 480, 635, 600, 2.2 * k) + wire(995, 480, 995, 600, 4.4 * k) + wire(1355, 480, 1355, 600, 6.2 * k) + wire(1280, 410, 1530, 410, 7.8 * k)")

a = s.index("    const S = NARR.v13;"); b = s.index('  } else { set("links"')
blk = s[a:b].replace("const S = NARR.v13;", "const S = NARR.v13, k = D.v13 / 6.72;")
import re
blk = re.sub(r"S \+ ([0-9]*\.?[0-9]+)", r"S + \1 * k", blk)
s = s[:a] + blk + s[b:]

open(p, "w", encoding="utf-8").write(s)
css = open("scenes/_css.html", encoding="utf-8").read()
open("scenes/index.html", "w", encoding="utf-8").write(s.replace("<!--CSS-->", css))
print("patched")
