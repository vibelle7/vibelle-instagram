"""Extrai quadros (fotos) de vídeos do Pexels. Uso: python3 quadros.py videos/<spec>.json
spec: {"quadros":[{"url":..., "t":2.0, "saida":"media/quadros/x.jpg"}]}"""
import json, subprocess, sys, urllib.request, os
spec = json.load(open(sys.argv[1], encoding="utf-8"))
os.makedirs("tmpq", exist_ok=True)
for n, q in enumerate(spec["quadros"]):
    raw = f"tmpq/{abs(hash(q['url']))}.mp4"
    if not os.path.exists(raw):
      req = urllib.request.Request(q["url"], headers={"User-Agent": "Mozilla/5.0"})
      open(raw, "wb").write(urllib.request.urlopen(req, timeout=180).read())
    os.makedirs(os.path.dirname(q["saida"]), exist_ok=True)
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(q["t"]), "-i", raw, "-frames:v", "1", "-q:v", "2", q["saida"]])
    if r.returncode != 0 or not os.path.exists(q["saida"]):
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-sseof", "-0.5", "-i", raw, "-frames:v", "1", "-q:v", "2", q["saida"]])
    print("ok" if r.returncode == 0 else "FALHOU", q["saida"])
