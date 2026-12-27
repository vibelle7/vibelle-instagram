"""Teste controlado: a resposta privada a um comentário aceita texto junto das cartas?

A documentação da Meta não diz. Só age sobre UM comentário cujo texto seja exatamente o
código combinado, feito nas últimas 24 horas por uma conta de teste da Vibelle. Ordem:
1. o texto de abertura e as três cartas em imagem, numa única mensagem;
2. só se a Meta recusar, quatro cartões deslizantes com imagem, título e apoio, sem botão.
Capa + três cartas sem texto já foi aceito em 27/12/2026.
Para no primeiro aceite. Uso: testar_direct.py CODIGO (seis dígitos ou mais)
Com --localizar depois do código, só diz se o comentário chega ao robô: não envia nada
e não depende do acesso ao direct.
Com --responder, publica a resposta aprovada nesse comentário, só se o direct já saiu.
Log público: só códigos de erro, nunca usuário ou texto.
"""
import json, re, sys
from datetime import datetime, timedelta, timezone

import publish
from despertar import Estado, IMAGENS, ME, NOS, enviar, paginas, passo, quando

ABERTURA = "Que bom que você chegou. Escrevi três cartas para você, para ler uma por vez. A porta está aberta."
CARTOES = [
    ("Que bom que você chegou", "Escrevi três cartas para você, para ler uma por vez."),
    ("Carta 1: O desejo também chega depois", "Comece por aqui, com calma."),
    ("Carta 2: O que acende e o que apaga você", "Siga para esta quando quiser."),
    ("Carta 3: A janela", "Deixe esta para o fim. A porta está aberta."),
]


def imagem(arquivo):
    return publish.url(f"despertar/{arquivo}")


TENTATIVAS = [
    ("texto_e_cartas", {"text": ABERTURA, "attachments": [
        {"type": "image", "payload": {"url": imagem(a)}} for a in IMAGENS[1:]]}),
    ("cartoes", {"attachment": {"type": "template", "payload": {"template_type": "generic", "elements": [
        {"title": titulo, "subtitle": apoio, "image_url": imagem(a)} for a, (titulo, apoio) in zip(IMAGENS, CARTOES)]}}}),
]


def achar(codigo, agora):
    """Procura o código em todos os posts: quem identifica o teste é o código, não o post."""
    if not re.fullmatch(r"\d{6,}", codigo):
        raise SystemExit("nada enviado: o código precisa ter seis dígitos ou mais")
    campos = "id,comments.limit(50){id,text,timestamp,username}"
    achados = [c for m in paginas(f"{ME}/media", fields=campos, limit="50") for c in m.get("comments", {}).get("data", [])
               if (c.get("text") or "").strip() == codigo and c.get("username") != NOS
               and agora - quando(c["timestamp"]) < timedelta(hours=24)]
    if len(achados) != 1:
        raise SystemExit(f"nada enviado: {len(achados)} comentário(s) com o código (precisa ser exatamente 1)")
    return achados[0]


def testar(codigo, estado, agora):
    comentario = achar(codigo, agora)["id"]
    ficha = estado.dados.setdefault("testes", {}).setdefault(comentario, {})
    for nome, mensagem in TENTATIVAS:
        if passo(estado, ficha, nome, lambda: enviar(f"{ME}/messages", {"recipient": {"comment_id": comentario}, "message": mensagem})):
            print(f"ACEITO: {nome}. Conferir no celular da conta de teste.")
            return nome
        if ficha[nome] == "incerto":
            print(f"sem confirmação em {nome}: conferir no celular antes de tentar de novo")
            return None
    print("a Meta recusou as duas formas")
    return None


def responder(codigo, texto, estado, agora):
    c = achar(codigo, agora)
    ficha = estado.dados.get("testes", {}).get(c["id"], {})
    if not any(ficha.get(nome) == "ok" for nome, _ in TENTATIVAS):
        raise SystemExit("nada publicado: o direct deste comentário não saiu")
    ja = ficha.get("publico")
    if passo(estado, ficha, "publico", lambda: enviar(f"{c['id']}/replies", {"message": texto.format(usuario=c["username"])})):
        print("resposta pública já estava no ar" if ja else "ACEITO: resposta pública")
        return True
    print("resposta pública não confirmada: conferir no Instagram")
    return False


if __name__ == "__main__":
    try:
        agora = datetime.now(timezone.utc)
        if "--localizar" in sys.argv[2:]:
            achar(sys.argv[1], agora)
            print("o comentário CHEGOU ao robô; nada foi enviado")
        elif "--responder" in sys.argv[2:]:
            texto = json.load(open("despertar.json", encoding="utf-8"))["comentario_publico"]
            responder(sys.argv[1], texto, Estado().carregar(), agora)
        else:
            testar(sys.argv[1], Estado().carregar(), agora)
    except Exception as e:
        sys.exit(f"falhou: {type(e).__name__}")
