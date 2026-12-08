"""Monta um Reel a partir de clipes de vídeo (Pexels) + textos + trilha. Roda no GitHub Actions.
Uso: python3 montar_video.py videos/<arquivo>.json"""
import json, subprocess, sys, urllib.request, os
spec = json.load(open(sys.argv[1], encoding="utf-8"))
os.makedirs("tmpv", exist_ok=True)
parts = []
for n, c in enumerate(spec["clipes"]):
    raw = f"tmpv/raw{n}.mp4"
    req = urllib.request.Request(c["url"], headers={"User-Agent": "Mozilla/5.0"})
    open(raw, "wb").write(urllib.request.urlopen(req, timeout=120).read())
    out = f"tmpv/c{n}.mp4"
    grade = spec.get("grade") or "eq=saturation=0.85:brightness=-0.03,colorbalance=rs=0.06:gs=0.0:bs=-0.08:rm=0.05:bm=-0.06"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(c.get("inicio", 0)), "-t", str(c["dur"]), "-i", raw, "-an",
                    "-vf", f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,{grade},format=yuv420p",
                    "-c:v", "libx264", "-crf", "18", out], check=True)
    parts.append((out, c["dur"]))
xf = spec.get("xfade", 0.6)
inputs, fc, last, off = [], [], "0:v", 0.0
for p, _ in parts:
    inputs += ["-i", p]
for i in range(1, len(parts)):
    off += parts[i - 1][1] - xf
    fc.append(f"[{last}][{i}:v]xfade=transition=fade:duration={xf}:offset={off:.2f}[x{i}]")
    last = f"x{i}"
total = sum(d for _, d in parts) - xf * (len(parts) - 1)
k = len(parts)
for j, t in enumerate(spec.get("textos", [])):
    inputs += ["-loop", "1", "-t", f"{total:.2f}", "-i", t["png"]]
    fc.append(f"[{k+j}:v]format=rgba,fade=in:st={t['de']}:d=0.5:alpha=1" + (f",fade=out:st={t['ate']}:d=0.4:alpha=1" if t['ate'] < total else "") + f"[t{j}]")
    fc.append(f"[{last}][t{j}]overlay=0:0:shortest=1[o{j}]")
    last = f"o{j}"
fc.append(f"[{last}]fade=in:st=0:d=0.4,fade=out:st={total-0.6:.2f}:d=0.6,format=yuv420p[v]")
inputs += ["-stream_loop", "-1", "-i", spec["trilha"]]
a = k + len(spec.get("textos", []))
fc.append(f"[{a}:a]atrim=0:{total:.2f},afade=out:st={total-1.2:.2f}:d=1.2[a]")
subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                spec["saida"]], check=True)
print("ok", spec["saida"], f"{total:.1f}s")
