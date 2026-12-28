"""Teste controlado do fluxo DESPERTAR em UM comentário de uma conta amiga da Vibelle.

Uso: testar_direct.py CODIGO, em que CODIGO é:
  DESPERTAR             a própria palavra, só no post POST_TESTE e na última hora e meia
  seis dígitos ou mais  um código combinado, em qualquer post
Só age se houver exatamente um comentário assim na janela (24 horas para o código). Faz o mesmo que o
robô faria: resposta pública e, em seguida, o direct com o link de A Carta. Nunca repete.
Com --localizar depois do código, só diz se o comentário chega ao robô: não envia nada.
Log público: só códigos de erro, nunca usuário ou texto.
"""
import json, re, sys
from datetime import datetime, timedelta, timezone

from despertar import Estado, ME, NOS, carta, eh_despertar, enviar, paginas, passo, quando

POST_TESTE = "18130743442931021"  # carrossel "Seu desejo não sumiu", escolhido pela Vibelle em 28/12/2026
JANELA_PALAVRA = timedelta(minutes=90)  # curta: outras pessoas também comentam nesse post


def achar(codigo, agora):
    palavra = codigo.strip().upper() == "DESPERTAR"
    if not palavra and not re.fullmatch(r"\d{6,}", codigo):
        raise SystemExit("nada enviado: use DESPERTAR ou um código de seis dígitos ou mais")

    def serve(texto):
        return eh_despertar(texto) if palavra else (texto or "").strip() == codigo

    achados, viu_post = {}, None
    janela = JANELA_PALAVRA if palavra else timedelta(hours=24)
    for m in paginas(f"{ME}/media", fields="id,permalink,comments_count,comments.limit(50){id,text,timestamp,username}", limit="50"):
        do_teste = m["id"] == POST_TESTE
        if palavra and not do_teste:
            continue
        lidos = list(m.get("comments", {}).get("data", []))
        if do_teste:  # a leitura direta às vezes traz o que a outra não traz
            lidos += paginas(f"{m['id']}/comments", fields="id,text,timestamp,username", limit="50")
        if do_teste:
            viu_post = m.get("permalink")
            print(f"post de teste {viu_post}: Instagram conta {m.get('comments_count')}, chegam {len({c['id'] for c in lidos})}")
        for c in lidos:
            if serve(c.get("text")) and c.get("username") != NOS and agora - quando(c["timestamp"]) < janela:
                achados[c["id"]] = c
    if len(achados) != 1:
        raise SystemExit(f"nada enviado: {len(achados)} comentário(s) de teste (precisa ser exatamente 1){'' if viu_post else '; post de teste NÃO encontrado'}")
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
            hora = quando(achar(sys.argv[1], agora)["timestamp"]) - timedelta(hours=3)
            print(f"o comentário CHEGOU ao robô, feito às {hora:%H:%M} de Brasília; nada foi enviado")
        else:
            texto = json.load(open("despertar.json", encoding="utf-8"))["comentario_publico"]
            if not testar(sys.argv[1], texto, Estado().carregar(), agora):
                sys.exit("teste incompleto: conferir no Instagram")
    except Exception as e:
        sys.exit(f"falhou: {type(e).__name__}")
