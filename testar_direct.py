"""Teste controlado do fluxo DESPERTAR em UM comentário de uma conta amiga da Vibelle.

Uso: testar_direct.py CODIGO, em que CODIGO é:
  DESPERTAR             a própria palavra, só no post antigo POST_TESTE
  seis dígitos ou mais  um código combinado, em qualquer post
Só age se houver exatamente um comentário assim nas últimas 24 horas. Faz o mesmo que o
robô faria: resposta pública e, em seguida, o direct com o link de A Carta. Nunca repete.
Com --localizar depois do código, só diz se o comentário chega ao robô: não envia nada.
Log público: só códigos de erro, nunca usuário ou texto.
"""
import json, re, sys
from datetime import datetime, timedelta, timezone

from despertar import Estado, ME, NOS, carta, eh_despertar, enviar, paginas, passo, quando

POST_TESTE = "DhDj3_ojyeQ"  # antigo, de baixo movimento; nunca o carrossel impulsionado


def achar(codigo, agora):
    palavra = codigo.strip().upper() == "DESPERTAR"
    if not palavra and not re.fullmatch(r"\d{6,}", codigo):
        raise SystemExit("nada enviado: use DESPERTAR ou um código de seis dígitos ou mais")

    def serve(texto):
        return eh_despertar(texto) if palavra else (texto or "").strip() == codigo

    achados, viu_post = {}, False
    for m in paginas(f"{ME}/media", fields="id,permalink,comments.limit(50){id,text,timestamp,username}", limit="50"):
        do_teste = POST_TESTE in m.get("permalink", "")
        if palavra and not do_teste:
            continue
        viu_post |= do_teste
        lidos = list(m.get("comments", {}).get("data", []))
        if do_teste:  # a leitura direta às vezes traz o que a outra não traz
            lidos += paginas(f"{m['id']}/comments", fields="id,text,timestamp,username", limit="50")
        for c in lidos:
            if serve(c.get("text")) and c.get("username") != NOS and agora - quando(c["timestamp"]) < timedelta(hours=24):
                achados[c["id"]] = c
    if len(achados) != 1:
        raise SystemExit(f"nada enviado: {len(achados)} comentário(s) de teste (precisa ser exatamente 1); post de teste {'encontrado' if viu_post else 'NÃO encontrado'}")
    return next(iter(achados.values()))


def testar(codigo, publico, estado, agora):
    c = achar(codigo, agora)
    ficha = estado.dados.setdefault("testes", {}).setdefault(c["id"], {})
    respondeu = passo(estado, ficha, "publico", lambda: enviar(f"{c['id']}/replies", {"message": publico}))
    direct = passo(estado, ficha, "direct", lambda: carta(c["id"]))
    print(f"resposta pública: {'ACEITA' if respondeu else ficha['publico']}; direct: {'ACEITO' if direct else ficha['direct']}")
    return respondeu and direct


if __name__ == "__main__":
    try:
        agora = datetime.now(timezone.utc)
        if "--localizar" in sys.argv[2:]:
            achar(sys.argv[1], agora)
            print("o comentário CHEGOU ao robô; nada foi enviado")
        else:
            texto = json.load(open("despertar.json", encoding="utf-8"))["comentario_publico"]
            if not testar(sys.argv[1], texto, Estado().carregar(), agora):
                sys.exit("teste incompleto: conferir no Instagram")
    except Exception as e:
        sys.exit(f"falhou: {type(e).__name__}")
