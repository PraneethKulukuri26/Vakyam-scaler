"""Generate narration + shopkeeper speech with Sarvam bulbul:v3, normalised to 48 kHz WAV."""
import base64, json, subprocess, sys, httpx
from pathlib import Path
sys.path.insert(0, "tools"); from env import load
K = load()["SARVAM_API_KEY"]; S = json.load(open("tools/script.json", encoding="utf-8"))
out = Path("audio"); durs = {}
def tts(text, cfg, path):
    raw = path.with_suffix(".raw.wav")
    if not raw.exists():
        r = httpx.post("https://api.sarvam.ai/text-to-speech", headers={"api-subscription-key": K}, timeout=90,
            json={"text": text, "target_language_code": cfg["lang"], "speaker": cfg["speaker"],
                  "model": "bulbul:v3", "pace": cfg.get("pace", 1.0)})
        r.raise_for_status(); raw.write_bytes(base64.b64decode(r.json()["audios"][0]))
    # trim leading/trailing silence, loudness-normalise, 48 kHz mono
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-af",
        "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,loudnorm=I=-16:TP=-1.5",
        "-ar", "48000", "-ac", "1", str(path)], check=True)
    d = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]))
    durs[path.stem] = round(d, 3); print(path.stem, round(d, 2), "s")
for l in S["lines"]: tts(l["text"], {**S["narrator"], **({"pace": l["pace"]} if "pace" in l else {})}, out / f"{l['id']}.wav")
for l in S["speech"]: tts(l["text"], {**S["shopkeeper"], **({"speaker": l["speaker"], "lang": l["lang"]} if "speaker" in l else {}), **({"pace": l["pace"]} if "pace" in l else {})}, out / f"{l['id']}.wav")
json.dump(durs, open("audio/durations.json", "w"), indent=1)
print("total narration", round(sum(v for k, v in durs.items() if k.startswith("n")), 1))
