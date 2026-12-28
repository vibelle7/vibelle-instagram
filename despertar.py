"""Fluxo DESPERTAR do @sejavibelle: comentário -> uma única mensagem no direct.

1. Alguém comenta "Despertar" num dos posts de despertar.json.
2. O robô responde ao comentário em público.
3. Logo em seguida manda no direct o texto de abertura e o PDF das três cartas, sem link.
   A Meta permite UMA mensagem a quem só comentou, então tudo vai nela.
O robô nunca lê nem responde conversas: quem escreve de volta fala com a Vibelle.

Uso: despertar.py             roda (só envia com "ligado" true, "desde" e "comentario_publico" preenchidos)
     despertar.py --conferir  só leitura: diz o que a Meta deixa ler

Repositório PÚBLICO: nada de nomes, usuários, ids ou textos de terceiros no log nem em
arquivo aberto. O estado vai cifrado (chave derivada do IG_TOKEN) para o ramo "despertar-estado".
Cada envio é registrado ANTES de acontecer: se algo cair no meio, o robô prefere não
repetir, e o caso fica para conferência humana.
"""
import json, os, re, subprocess, sys, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

import publish
from publish import ME, call

NOS = "sejavibelle"
RAMO = "despertar-estado"
JANELA_COMENTARIO = timedelta(days=6, hours=20)  # a Meta aceita 7 dias
MAX_POR_RODADA = 20
ABERTURA = "Que bom que você chegou. Escrevi três cartas para você, para ler uma por vez. A porta está aberta."
# O GitHub entrega PDF sem o tipo certo; o site da Vibelle entrega application/pdf.
ARQUIVO = {"type": "file", "payload": {"url": "https://sejavibelle.com.br/despertar/tres-cartas-para-voce.pdf"}}

# Só palavras que acompanham o pedido. Qualquer outra (crítica, pergunta, spam, @) fica para revisão.
CORTESIA = set("""oi ola bom boa dia tarde noite eu quero queria gostaria de receber sim por favor pfv pf me envia
    envie enviar manda mande mandar as os cartas carta leituras leitura obrigada obrigado amei linda lindo
    aqui tambem tb vibelle sejavibelle a o e""".split())


def palavras(texto):
    s = unicodedata.normalize("NFD", (texto or "").lower())
    return re.findall(r"[a-z0-9]+", "".join(c for c in s if not unicodedata.combining(c)))


def suspeito(texto):
    return bool(re.search(r"[@?]|https?:|www\.|\.com", texto or "", re.I))


def eh_despertar(texto):
    p = palavras(texto)
    return "despertar" in p and not suspeito(texto) and set(p) <= CORTESIA | {"despertar"}


def quando(s):
    return datetime.fromisoformat(s.replace("+0000", "+00:00"))


class Recusado(Exception):
    """A Meta respondeu que não enviou: é seguro tentar de novo ou desistir."""


class Incerto(Exception):
    """Sem resposta clara: pode ter sido enviado. Nunca repetir sozinho."""


def enviar(caminho, corpo):
    req = urllib.request.Request(
        f"{publish.API}/{caminho}", data=json.dumps(corpo).encode(), method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {publish.TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            erro = json.loads(e.read()).get("error", {})
        except Exception:
            erro = {}
        # Só códigos: a mensagem da Meta pode trazer dados da pessoa.
        resumo = f"http {e.code} código {erro.get('code')} sub {erro.get('error_subcode')}"
        raise (Recusado if 400 <= e.code < 500 else Incerto)(resumo)
    except Exception as e:
        raise Incerto(type(e).__name__)


class Estado:
    """{"comentarios": {id: situação}, "pessoas": [usuários já atendidos]}, cifrado no ramo RAMO."""

    def __init__(self):
        self.dados = {"comentarios": {}, "pessoas": []}

    def _git(self, *a, **k):
        return subprocess.run(["git", *a], check=True, capture_output=True, **k).stdout

    def _openssl(self, dado, *extra):
        return subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-pass", "env:IG_TOKEN", *extra],
                              input=dado, check=True, capture_output=True).stdout

    def carregar(self):
        # Falha de rede ou de chave interrompe a rodada: sem memória, o robô poderia repetir envios.
        if self._git("ls-remote", "origin", f"refs/heads/{RAMO}").strip():
            self._git("fetch", "-q", "--depth=1", "origin", RAMO)
            self.dados = json.loads(self._openssl(self._git("show", "FETCH_HEAD:estado.enc"), "-d"))
        return self

    def salvar(self):
        cifrado = self._openssl(json.dumps(self.dados).encode(), "-salt")
        blob = self._git("hash-object", "-w", "--stdin", input=cifrado).decode().strip()
        arvore = self._git("mktree", input=f"100644 blob {blob}\testado.enc\n".encode()).decode().strip()
        autor = {f"GIT_{q}_{c}": v for q in ("AUTHOR", "COMMITTER")
                 for c, v in (("NAME", "vibelle-robo"), ("EMAIL", "robo@users.noreply.github.com"))}
        commit = self._git("commit-tree", arvore, "-m", "estado (cifrado)", env={**os.environ, **autor}).decode().strip()
        self._git("push", "-qf", "origin", f"{commit}:refs/heads/{RAMO}")


def paginas(caminho, limite=10, **params):
    for _ in range(limite):
        r = call("GET", caminho, **params)
        yield from r.get("data", [])
        depois = r.get("paging", {}).get("cursors", {}).get("after")
        if not depois or not r.get("paging", {}).get("next"):
            return
        params["after"] = depois


def passo(estado, ficha, chave, acao):
    """Registra, envia e confirma. Devolve True se enviou; 'incerto' nunca é repetido."""
    if ficha.get(chave) == "ok":
        return True
    if ficha.get(chave):
        return False
    ficha[chave] = "incerto"
    estado.salvar()
    try:
        acao()
        ficha[chave] = "ok"
    except Recusado as e:
        print(f"recusado em {chave}: {e}")
        ficha[chave] = "recusado"
    except Incerto as e:
        print(f"sem confirmação em {chave}: {e}")
    estado.salvar()
    return ficha[chave] == "ok"


def cartas(comentario):
    """Texto de abertura + PDF das cartas numa só mensagem; se a Meta recusar o conjunto, só o PDF."""
    destino = {"comment_id": comentario}
    try:
        enviar(f"{ME}/messages", {"recipient": destino, "message": {"text": ABERTURA, "attachment": ARQUIVO}})
    except Recusado as e:
        # Recusa não gasta a mensagem do comentário.
        print(f"texto com PDF recusado ({e}); tentando só o PDF")
        enviar(f"{ME}/messages", {"recipient": destino, "message": {"attachment": ARQUIVO}})


def comentarios(cfg, estado, agora, n):
    vistos, pessoas = estado.dados["comentarios"], estado.dados["pessoas"]
    desde = quando(cfg["desde"])
    for post in cfg["posts"]:
        for c in paginas(f"{post}/comments", fields="id,text,timestamp,username,from,replies{username}", limit="50"):
            chegou, usuario = quando(c["timestamp"]), c.get("username")
            if usuario == NOS or chegou < desde or agora - chegou > JANELA_COMENTARIO:
                continue
            f = vistos.get(c["id"])
            if f is None:
                if not usuario or not eh_despertar(c.get("text")):
                    vistos[c["id"]] = {"revisar": True}
                    n["revisar"] += 1
                    continue
                if any(r.get("username") == NOS for r in c.get("replies", {}).get("data", [])):
                    vistos[c["id"]] = {"respondido_por_ela": True}
                    continue
                # Uma mensagem por pessoa, mesmo que comente de novo ou em outro post.
                if usuario in pessoas:
                    vistos[c["id"]] = {"repetido": True}
                    continue
                if n["novos"] >= MAX_POR_RODADA:
                    continue
                n["novos"] += 1
                f = vistos[c["id"]] = {}

            if any(f.get(k) for k in ("revisar", "respondido_por_ela", "repetido")):
                continue

            antes = dict(f)
            passo(estado, f, "publico", lambda: enviar(
                f"{c['id']}/replies", {"message": cfg["comentario_publico"].format(usuario=usuario)}))
            # As cartas são a promessa: vão mesmo que a resposta pública falhe.
            passo(estado, f, "direct", lambda: cartas(c["id"]))
            # Só quem teve o direct recusado pode tentar com outro comentário.
            if f["direct"] != "recusado" and usuario not in pessoas:
                pessoas.append(usuario)
            n["falhas"] += f != antes and any(v != "ok" for v in f.values())


def rodar(cfg, estado, agora):
    n = {"novos": 0, "revisar": 0, "falhas": 0}
    antes = json.dumps(estado.dados)
    try:
        comentarios(cfg, estado, agora, n)
    finally:
        if json.dumps(estado.dados) != antes:
            estado.salvar()
    print(json.dumps(n))
    return n


def conferir(cfg):
    """Só leitura; imprime apenas contagens e códigos de erro."""
    # Compara os dois caminhos de leitura em todo post que o Instagram diz ter comentário.
    for m in paginas(f"{ME}/media", fields="id,timestamp,media_product_type,comments_count,comments.limit(50){id,username}", limit="50"):
        if m["id"] in cfg["posts"] or m.get("comments_count"):
            direto = sum(1 for _ in paginas(f"{m['id']}/comments", fields="id", limit="50"))
            lidos = m.get("comments", {}).get("data", [])
            nossos = sum(c.get("username") == NOS for c in lidos)
            print(f"post {m['id']}: Instagram conta {m.get('comments_count')}, a API entrega {direto} direto e {len(lidos)} junto "
                  f"({nossos} da própria Vibelle); {m['media_product_type']} de {m['timestamp'][:10]}")
    try:
        r = call("GET", f"{ME}/conversations", platform="instagram", fields="id", limit="5")
        print(f"conversas do direct: acesso ok, {len(r.get('data', []))} nesta página")
    except Exception as e:
        # Erro de permissão descreve o app, não pessoas: pode ir para o log.
        achado = re.search(r'"message":\s*"([^"]*)".*?"code":\s*(\d+)', str(e))
        print("conversas do direct: recusado,", achado.groups() if achado else type(e).__name__)


def main():
    cfg = json.load(open("despertar.json", encoding="utf-8"))
    if "--conferir" in sys.argv:
        return conferir(cfg)
    if not (cfg["ligado"] is True and cfg["desde"] and cfg["comentario_publico"]):
        print("DESPERTAR desligado: nada lido, nada enviado")
        return
    if rodar(cfg, Estado().carregar(), datetime.now(timezone.utc))["falhas"]:
        # Rodada vermelha: o GitHub avisa por e-mail e a Vibelle responde essa pessoa à mão.
        sys.exit("envio sem confirmação ou recusado: conferir no Instagram")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Sem detalhes no log público: a mensagem poderia conter dados de alguém.
        sys.exit(f"falhou: {type(e).__name__}")
