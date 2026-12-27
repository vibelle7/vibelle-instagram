"""Teste controlado: a resposta privada a um comentário aceita as cartas em imagem?

A documentação da Meta não diz. Só age sobre UM comentário cujo texto seja exatamente o
código combinado, feito nas últimas 24 horas por uma conta de teste da Vibelle. Ordem:
1. capa + três cartas, quatro imagens numa única mensagem;
2. só se a Meta recusar, um PDF com as três cartas.
Para no primeiro aceite. Uso: testar_direct.py CODIGO (seis dígitos ou mais)
Com --localizar depois do código, só diz se o comentário chega ao robô: não envia nada
e não depende do acesso ao direct.
Log público: só códigos de erro, nunca usuário ou texto.
"""
import re, sys
from datetime import datetime, timedelta, timezone

import publish
from despertar import Estado, ME, NOS, enviar, paginas, passo, quando

IMAGENS = ["capa.jpg", "carta-1.jpg", "carta-2.jpg", "carta-3.jpg"]


# O GitHub entrega PDF sem o tipo certo; o site da Vibelle entrega application/pdf.
PDF = "https://sejavibelle.com.br/despertar/tres-cartas.pdf"


def anexo(tipo, url):
    return {"type": tipo, "payload": {"url": url}}


TENTATIVAS = [
    ("quatro_imagens", {"attachments": [anexo("image", publish.url(f"despertar/{a}")) for a in IMAGENS]}),
    ("pdf", {"attachment": anexo("file", PDF)}),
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
    return achados[0]["id"]


def testar(codigo, estado, agora):
    comentario = achar(codigo, agora)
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


if __name__ == "__main__":
    try:
        agora = datetime.now(timezone.utc)
        if "--localizar" in sys.argv[2:]:
            achar(sys.argv[1], agora)
            print("o comentário CHEGOU ao robô; nada foi enviado")
        else:
            testar(sys.argv[1], Estado().carregar(), agora)
    except Exception as e:
        sys.exit(f"falhou: {type(e).__name__}")
