"""Lê os comentários do @sejavibelle (só leitura; nunca responde nada).

Posts dos últimos 7 dias + posts fixos (manifesto e DESPERTAR).
Este repositório é público: o texto e o nome de quem comenta nunca vão para o log
nem para arquivo aberto. O workflow cifra a saída antes de guardá-la.
"""
import json, sys
from datetime import datetime, timedelta, timezone

from publish import ME, TOKEN, call

DIAS = 7
FIXOS = {
    "17919223719563959": "manifesto",
    "18130743442931021": "DESPERTAR",
}
CAMPOS_POST = "id,timestamp,permalink,caption,comments_count,media_product_type"
CAMPOS = "id,text,timestamp,username"


def paginas(path, **params):
    while True:
        r = call("GET", path, **params)
        yield from r.get("data", [])
        depois = r.get("paging", {}).get("cursors", {}).get("after")
        if not depois or not r.get("paging", {}).get("next"):
            return
        params["after"] = depois


def posts():
    corte = datetime.now(timezone.utc) - timedelta(days=DIAS)
    achados = {}
    for m in paginas(f"{ME}/media", fields=CAMPOS_POST, limit="50"):
        if datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") < corte:
            break
        achados[m["id"]] = m
    for mid in FIXOS:
        if mid not in achados:
            achados[mid] = call("GET", mid, fields=CAMPOS_POST)
    return achados.values()


def permissoes():
    """Nomes das permissões do token (sem dados pessoais), para diagnóstico."""
    try:
        d = call("GET", "debug_token", input_token=TOKEN)["data"]
        return sorted(d.get("scopes", []))
    except Exception as e:
        return [f"não deu para conferir: {str(e)[:150]}"]


def main(destino):
    print("permissões do token:", ", ".join(permissoes()))
    saida = {"gerado_em": datetime.now(timezone.utc).isoformat(), "posts": []}
    for m in posts():
        m["fixo"] = FIXOS.get(m["id"])
        m["comentarios"] = []
        # comments_count pode atrasar ou omitir ocultos: consulta sempre
        for c in paginas(f"{m['id']}/comments", fields=CAMPOS, limit="50"):
            c["respostas"] = list(paginas(f"{c['id']}/replies", fields=CAMPOS, limit="50"))
            m["comentarios"].append(c)
        saida["posts"].append(m)
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False)
    contagem = sum(m.get("comments_count") or 0 for m in saida["posts"])
    lidos = sum(1 + len(c["respostas"]) for m in saida["posts"] for c in m["comentarios"])
    sem_nome = sum(not c.get("username") for m in saida["posts"] for c in m["comentarios"])
    print(f"posts: {len(saida['posts'])}; contagem do Instagram: {contagem}; lidos: {lidos}; sem nome: {sem_nome}")


if __name__ == "__main__":
    main(sys.argv[1])
