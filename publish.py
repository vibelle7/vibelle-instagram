"""Robô de publicação do @sejavibelle (Instagram API com Instagram Login).

Lê agenda.json, publica o que já passou do horário e ainda não saiu,
e registra em publicados.json. Roda a cada 15 minutos pelo GitHub Actions.
Segredos (no GitHub, nunca no código): IG_TOKEN. Variável: MEDIA_BASE_URL.
"""
import json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

TOKEN_RAW = os.environ.get("IG_TOKEN", "").strip()
IG_ID = os.environ.get("IG_USER_ID", "17841456338794020")  # @sejavibelle
# Token do login do Instagram (começa com IG) usa graph.instagram.com/me;
# token do login unificado/Facebook usa graph.facebook.com/<id da conta>.
if TOKEN_RAW.startswith("IG"):
    API, ME = "https://graph.instagram.com/v21.0", "me"
else:
    API, ME = "https://graph.facebook.com/v21.0", IG_ID
TZ = timezone(timedelta(hours=-3))  # São Paulo
TOKEN = TOKEN_RAW
BASE = os.environ.get("MEDIA_BASE_URL", "").rstrip("/")
DRY = os.environ.get("DRY_RUN") == "1"


def call(method, path, **params):
    params["access_token"] = TOKEN
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{path}: {e.code} {e.read().decode()[:300]}")


def wait_ready(cid, tries=40):
    for _ in range(tries):
        st = call("GET", cid, fields="status_code,status")
        st, detalhe = st.get("status_code"), st.get("status")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {cid}: {st} {detalhe}")
        time.sleep(15)
    raise RuntimeError(f"container {cid}: timeout")


def url(f):
    return f"{BASE}/{urllib.parse.quote(f)}"


def publish(item):
    kind, files, caption = item["tipo"], item["arquivos"], item.get("legenda", "")
    if kind == "foto":
        cid = call("POST", f"{ME}/media", image_url=url(files[0]), caption=caption)["id"]
    elif kind == "story":
        if files[0].endswith(".mp4"):
            cid = call("POST", f"{ME}/media", video_url=url(files[0]), media_type="STORIES")["id"]
        else:
            cid = call("POST", f"{ME}/media", image_url=url(files[0]), media_type="STORIES")["id"]
    elif kind == "reel":
        cid = call("POST", f"{ME}/media", video_url=url(files[0]), media_type="REELS", caption=caption, share_to_feed="true")["id"]
    elif kind == "carrossel":
        kids = [call("POST", f"{ME}/media", image_url=url(f), is_carousel_item="true")["id"] for f in files]
        for k in kids:
            wait_ready(k)
        cid = call("POST", f"{ME}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
    else:
        raise ValueError(f"tipo desconhecido: {kind}")
    wait_ready(cid)
    return call("POST", f"{ME}/media_publish", creation_id=cid)["id"]


def check():
    """Só confere o token, sem publicar nada."""
    info = call("GET", ME, fields="username")
    print("token válido para @" + info.get("username", "?"))


def insights(mid, metrics):
    out = {}
    try:
        r = call("GET", f"{mid}/insights", metric=",".join(metrics))
        for d in r.get("data", []):
            out[d["name"]] = d["values"][0]["value"] if d.get("values") else d.get("total_value", {}).get("value")
    except Exception:
        for m in metrics:
            try:
                r = call("GET", f"{mid}/insights", metric=m)
                d = r["data"][0]
                out[m] = d["values"][0]["value"] if d.get("values") else d.get("total_value", {}).get("value")
            except Exception as e:
                out[m] = None
                out.setdefault("_erro", str(e)[:200])
    return out


def relatorio():
    """Desempenho de cada peça publicada; grava relatorio.json."""
    agenda = {i["id"]: i for i in json.load(open("agenda.json", encoding="utf-8"))}
    done = json.load(open("publicados.json", encoding="utf-8"))
    conta = call("GET", ME, fields="username,followers_count,media_count")
    rel = {"gerado_em": datetime.now(TZ).isoformat(), "conta": conta, "pecas": {}}
    for pid, p in done.items():
        tipo = agenda.get(pid, {}).get("tipo", "?")
        mid = p["media_id"]
        if tipo == "story":
            base = {}
            met = ["reach", "views", "replies", "shares", "total_interactions", "navigation"]
        else:
            try:
                base = call("GET", mid, fields="like_count,comments_count,permalink")
            except Exception as e:
                base = {"erro": str(e)[:120]}
            met = ["reach", "views", "saved", "shares", "total_interactions"]
        rel["pecas"][pid] = {"tipo": tipo, **base, **insights(mid, met)}
        print(pid, json.dumps(rel["pecas"][pid], ensure_ascii=False))
    json.dump(rel, open("relatorio.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def conta_insights():
    """Métricas da conta dia a dia (só leitura); grava conta-insights.json."""
    hoje = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    ini = int((hoje - timedelta(days=12)).timestamp())
    fim = int(hoje.timestamp())
    out = {"gerado_em": datetime.now(TZ).isoformat(), "serie": {}, "total": {}}
    for m in ["follower_count", "reach"]:
        try:
            r = call("GET", f"{ME}/insights", metric=m, period="day", since=ini, until=fim)
            out["serie"][m] = {v["end_time"][:10]: v["value"] for v in r["data"][0]["values"]}
        except Exception as e:
            out["serie"][m] = {"_erro": str(e)[:200]}
    tv = ["reach", "views", "profile_views", "accounts_engaged", "total_interactions",
          "follows_and_unfollows", "website_clicks", "likes", "saves", "shares"]
    d = hoje - timedelta(days=12)
    while d < hoje:
        a, b = int(d.timestamp()), int((d + timedelta(days=1)).timestamp())
        dia = {}
        for m in tv:
            try:
                kw = {"breakdown": "follow_type"} if m == "follows_and_unfollows" else {}
                r = call("GET", f"{ME}/insights", metric=m, period="day", metric_type="total_value",
                         since=a, until=b, **kw)
                t = r["data"][0]["total_value"]
                dia[m] = t.get("value")
                if kw:
                    dia[m + "_detalhe"] = t.get("breakdowns")
            except Exception as e:
                dia[m] = None
                dia.setdefault("_erro", str(e)[:150])
        out["total"][d.strftime("%Y-%m-%d")] = dia
        print(d.date(), json.dumps(dia, ensure_ascii=False)[:300])
        d += timedelta(days=1)
    out["midias"] = []
    r = call("GET", f"{ME}/media", fields="timestamp,media_type,media_product_type,caption,permalink,like_count,comments_count", limit="50")
    for m in r.get("data", []):
        item = {k: m.get(k) for k in ["timestamp", "media_type", "media_product_type", "permalink", "like_count", "comments_count"]}
        item["legenda"] = (m.get("caption") or "")[:120]
        item.update(insights(m["id"], ["reach", "views", "saved", "shares", "total_interactions"]))
        out["midias"].append(item)
    json.dump(out, open("conta-insights.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    if "--check" in sys.argv:
        return check()
    if "--midias" in sys.argv:
        r = call("GET", f"{ME}/media", fields="timestamp,media_type,caption,permalink", limit="50")
        for m in r.get("data", []):
            print("MIDIA", m.get("timestamp"), m.get("media_type"), m.get("permalink"), (m.get("caption") or "").replace(chr(10), " ")[:90])
        return
    if "--relatorio" in sys.argv:
        return relatorio()
    if "--conta" in sys.argv:
        return conta_insights()
    agenda = json.load(open("agenda.json", encoding="utf-8"))
    done = json.load(open("publicados.json", encoding="utf-8")) if os.path.exists("publicados.json") else {}
    now = datetime.now(TZ)
    pend = [i for i in agenda if i.get("aprovado") is True and i["id"] not in done
            and datetime.fromisoformat(i["quando"]).replace(tzinfo=TZ) <= now
            and now - datetime.fromisoformat(i["quando"]).replace(tzinfo=TZ) < timedelta(hours=6)]
    if not pend:
        print("nada para publicar agora"); return
    if not TOKEN and not DRY:
        sys.exit("IG_TOKEN ausente")
    erros = 0
    for item in sorted(pend, key=lambda i: i["quando"]):
        if DRY:
            print("DRY", item["id"], item["tipo"], [url(f) for f in item["arquivos"]]); continue
        try:
            mid = publish(item)
            done[item["id"]] = {"media_id": mid, "publicado_em": datetime.now(TZ).isoformat()}
            print("ok", item["id"], mid)
        except Exception as e:
            erros += 1
            print("ERRO", item["id"], e)
    json.dump(done, open("publicados.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if erros:
        sys.exit(1)


if __name__ == "__main__":
    main()
