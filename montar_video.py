"""Monta um Reel a partir de clipes de vídeo (Pexels) + textos + trilha. Roda no GitHub Actions.
Uso: python3 montar_video.py videos/<arquivo>.json"""
import json, subprocess, sys, urllib.request, os
spec = json.load(open(sys.argv[1], encoding="utf-8"))
os.makedirs("tmpv", exist_ok=True)
os.makedirs(os.path.dirname(spec["saida"]), exist_ok=True)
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
enc = spec.get("encerramento")  # card final do logo (Pereira 10/12): xfade 0.8s, card ~2.2s, audio fade-out 2.7s
afo = 1.2
if enc:
    inputs += ["-loop", "1", "-t", "3.0", "-i", enc]
    ce = k + len(spec.get("textos", []))
    fc.append(f"[{ce}:v]scale=1080:1920,fps=30,format=yuv420p,setsar=1[ce]")
    fc.append(f"[{last}]fps=30,format=yuv420p,setsar=1[pre]")
    fc.append(f"[pre][ce]xfade=transition=fade:duration=0.8:offset={total-0.8:.2f}[xe]")
    last = "xe"
    total += 2.2
    afo = 2.7
fc.append(f"[{last}]fade=in:st=0:d=0.4,fade=out:st={total-0.6:.2f}:d=0.6,format=yuv420p[v]")
trilha = spec["trilha"]
if trilha.startswith("http"):
    req = urllib.request.Request(trilha, headers={"User-Agent": "Mozilla/5.0"})
    open("tmpv/trilha.mp3", "wb").write(urllib.request.urlopen(req, timeout=120).read())
    trilha = "tmpv/trilha.mp3"
ini = spec.get("trilha_inicio", 0)
if ini == "auto":
    # trecho com mais energia (depois da introdução), para a música entrar já no ritmo
    import array
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", trilha, "-ac", "1", "-ar", "4000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    a16 = array.array("h", pcm)
    sec = [sum(x * x for x in a16[i:i + 4000]) / 4000 for i in range(0, len(a16) - 4000, 4000)]
    w = int(total) + 1
    best, ini = -1, 0
    for st in range(8, max(9, len(sec) - w - 3)):
        e = sum(sec[st:st + w]) / w
        if e > best * 1.05:
            best, ini = e, st
    print("trilha_inicio auto:", ini, "s")
inputs += ["-ss", str(ini), "-stream_loop", "-1", "-i", trilha]
a = k + len(spec.get("textos", [])) + (1 if enc else 0)
fc.append(f"[{a}:a]atrim=0:{total:.2f},afade=in:st=0:d=0.4,afade=out:st={total-afo:.2f}:d={afo}[a]")
subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                spec["saida"]], check=True)
print("ok", spec["saida"], f"{total:.1f}s")
