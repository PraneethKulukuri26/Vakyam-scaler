"""Build the soundtrack: narration + shopkeeper speech at timeline positions, over a soft ducked pad."""
import json, subprocess
from pathlib import Path

TL = json.load(open("out/timeline.json", encoding="utf-8"))
END = TL["T"]["end"]
A = Path("audio")

# ---------- 1. ambient pad (synthesised, royalty-free) ----------
def hz(n):  # MIDI note -> Hz
    return 440 * 2 ** ((n - 69) / 12)

# D major, warm voicings: Dmaj9, Bm7, Gmaj7, A6sus  (MIDI notes)
CHORDS = [[50, 62, 66, 69, 76], [47, 62, 66, 69, 74], [43, 59, 62, 66, 71], [45, 61, 64, 66, 71]]
SEG = 6.0
pad_parts = []
n = int(END // SEG) + 2
for i in range(n):
    notes = CHORDS[i % 4]
    voices = []
    for j, m in enumerate(notes):
        f = hz(m)
        amp = 0.05 if j == 0 else 0.032
        # two slightly detuned sines per note + slow tremolo for movement
        voices.append(f"{amp}*sin(2*PI*{f:.3f}*t)*(0.85+0.15*sin(2*PI*0.21*t+{j}))")
        voices.append(f"{amp*0.6}*sin(2*PI*{f*1.004:.3f}*t+{j})")
    expr = "+".join(voices)
    out = A / f"pad_{i:02d}.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=48000:d={SEG+1.6}",
                    "-af", f"afade=t=in:d=1.6,afade=t=out:st={SEG-0.2}:d=1.8", "-ac", "1", str(out)], check=True)
    pad_parts.append((out, i * SEG))

inputs, filters = [], []
for k, (p, at) in enumerate(pad_parts):
    inputs += ["-i", str(p)]
    filters.append(f"[{k}]adelay={int(at*1000)}:all=1[p{k}]")
filters.append("".join(f"[p{k}]" for k in range(len(pad_parts))) + f"amix=inputs={len(pad_parts)}:normalize=0,"
               f"lowpass=f=2200,aecho=0.8:0.6:140|260:0.25|0.15,atrim=0:{END},"
               f"afade=t=in:d=2,afade=t=out:st={END-3}:d=3,volume=0.55[pad]")
subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters), "-map", "[pad]",
                "-ar", "48000", "-ac", "2", str(A / "pad.wav")], check=True)

# ---------- 2. voice track ----------
voice = [(A / f"{k}.wav", at) for k, at in TL["NARR"].items()]
voice += [(A / f"{k}.wav", v["at"]) for k, v in TL["SPEECH"].items()]
inputs, filters = [], []
for k, (p, at) in enumerate(voice):
    inputs += ["-i", str(p)]
    filters.append(f"[{k}]adelay={int(at*1000)}:all=1,apad=whole_dur={END}[v{k}]")
filters.append("".join(f"[v{k}]" for k in range(len(voice))) + f"amix=inputs={len(voice)}:normalize=0,atrim=0:{END}[voice]")
subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters), "-map", "[voice]",
                "-ar", "48000", "-ac", "2", str(A / "voice.wav")], check=True)

# ---------- 3. duck pad under voice, master ----------
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(A / "voice.wav"), "-i", str(A / "pad.wav"), "-filter_complex",
    "[0]asplit=2[v][key];"
    "[1][key]sidechaincompress=threshold=0.02:ratio=8:attack=40:release=600:makeup=1[duck];"
    "[v][duck]amix=inputs=2:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=11[out]",
    "-map", "[out]", "-ar", "48000", "-ac", "2", str(A / "mix.wav")], check=True)
d = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(A / "mix.wav")])
print("mix.wav", d.decode().strip(), "s")
