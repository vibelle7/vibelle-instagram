"""Fluxo DESPERTAR do @sejavibelle: comentário -> direct -> cartas.

1. Alguém comenta "Despertar" num dos posts de despertar.json.
2. O robô manda a abertura no direct e só então responde ao comentário em público.
3. A Meta permite UMA mensagem a quem só comentou. Quando a pessoa responde ao direct,
   abre-se a janela de 24 h e saem as três cartas e o fechamento.

Uso: despertar.py             roda (só envia com "ligado" e "convite_aprovado" true)
     despertar.py --conferir  só leitura: diz o que a Meta deixa ler

Repositório PÚBLICO: nada de nomes, usuários, ids ou textos de terceiros no log nem em
arquivo aberto. O estado vai cifrado (chave derivada do IG_TOKEN) para o ramo "despertar-estado".
Cada envio é registrado ANTES de acontecer: se algo cair no meio, o robô prefere não
repetir, e o caso fica para conferência humana.
"""
import json, os, re, subprocess, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

import publish
from publish import ME, call

NOS = "sejavibelle"
RAMO = "despertar-estado"
JANELA_COMENTARIO = timedelta(days=6, hours=20)  # a Meta aceita 7 dias
JANELA_CONVERSA = timedelta(hours=23)            # a Meta aceita 24 h
MAX_POR_RODADA = 20

# Só palavras que acompanham o pedido. Qualquer outra (crítica, pergunta, spam, @) fica para revisão.
CORTESIA = set("""oi ola bom boa dia tarde noite eu quero queria gostaria de receber sim por favor pfv pf me envia
    envie enviar manda mande mandar as os cartas carta leituras leitura obrigada obrigado amei linda lindo
    aqui tambem tb vibelle sejavibelle a o e""".split())
ACEITE = set("quero sim manda mande envia envie claro pode aceito despertar gostaria queria".split())


def palavras(texto):
    s = unicodedata.normalize("NFD", (texto or "").lower())
    return re.findall(r"[a-z0-9]+", "".join(c for c in s if not unicodedata.combining(c)))


def suspeito(texto):
    return bool(re.search(r"[@?]|https?:|www\.|\.com", texto or "", re.I))


def eh_despertar(texto):
    p = palavras(texto)
    return "despertar" in p and not suspeito(texto) and set(p) <= CORTESIA | {"despertar"}


def aceitou(texto):
    p = palavras(texto)
    return bool(ACEITE & set(p)) and not suspeito(texto) and set(p) <= CORTESIA | ACEITE | {"primeira", "ler", "abrir"}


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
    """{"comentarios": {id: situação}, "pessoas": {id: {...}}}, cifrado no ramo RAMO."""

    def __init__(self):
        self.dados = {"comentarios": {}, "pessoas": {}}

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
                # Uma sequência por pessoa, mesmo que comente de novo ou em outro post.
                if any(p["usuario"] == usuario for p in pessoas.values()):
                    vistos[c["id"]] = {"repetido": True}
                    continue
                if n["novos"] >= MAX_POR_RODADA:
                    continue
                n["novos"] += 1
                f = vistos[c["id"]] = {}

            if any(f.get(k) for k in ("revisar", "respondido_por_ela", "repetido")):
                continue

            def abrir():
                r = enviar(f"{ME}/messages", {"recipient": {"comment_id": c["id"]},
                                              "message": {"text": cfg["abertura"] + "\n\n" + cfg["convite"]}})
                pessoas[r["recipient_id"]] = {"usuario": usuario, "aberto": agora.isoformat()}

            # O comentário diz "te escrevi no direct": só sai se o direct saiu.
            if passo(estado, f, "direct", abrir):
                passo(estado, f, "publico", lambda: enviar(
                    f"{c['id']}/replies", {"message": cfg["comentario_publico"].format(usuario=usuario)}))


def conversas(cfg, estado, agora, n):
    for pid, p in estado.dados["pessoas"].items():
        if p.get("fechamento") or p.get("humano") or agora - quando(p["aberto"]) > timedelta(days=30):
            continue
        r = call("GET", f"{ME}/conversations", platform="instagram", user_id=pid,
                 fields="messages.limit(20){created_time,from,message}")
        if not r.get("data"):
            continue
        dela = [m for m in r["data"][0].get("messages", {}).get("data", [])
                if m.get("from", {}).get("id") == pid and quando(m["created_time"]) >= quando(p["aberto"])]
        if not dela:
            continue
        ultima = max(dela, key=lambda m: quando(m["created_time"]))
        if not aceitou(ultima.get("message")) or agora - quando(ultima["created_time"]) > JANELA_CONVERSA:
            p["humano"] = True  # escreveu outra coisa: quem responde é a Vibelle
            n["revisar"] += 1
            continue
        for i, arq in enumerate(cfg["cartas"], 1):
            if not passo(estado, p, f"carta{i}", lambda: enviar(f"{ME}/messages", {
                    "recipient": {"id": pid},
                    "message": {"attachment": {"type": "image", "payload": {"url": publish.url(arq)}}}})):
                break
            time.sleep(PAUSA)
        else:
            if passo(estado, p, "fechamento", lambda: enviar(
                    f"{ME}/messages", {"recipient": {"id": pid}, "message": {"text": cfg["fechamento"]}})):
                n["concluidos"] += 1


PAUSA = 4


def rodar(cfg, estado, agora):
    n = {"novos": 0, "concluidos": 0, "revisar": 0}
    try:
        comentarios(cfg, estado, agora, n)
        conversas(cfg, estado, agora, n)
    finally:
        estado.salvar()
    print(json.dumps(n))
    return n


def conferir(cfg):
    """Só leitura; imprime apenas contagens e códigos de erro."""
    for post in cfg["posts"]:
        m = call("GET", post, fields="comments_count")
        lidos = sum(1 for _ in paginas(f"{post}/comments", fields="id", limit="50"))
        print(f"post {post}: Instagram conta {m.get('comments_count')}, a API entrega {lidos}")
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
    if not (cfg["ligado"] is True and cfg["convite_aprovado"] is True and cfg["desde"]):
        print("DESPERTAR desligado: nada lido, nada enviado")
        return
    rodar(cfg, Estado().carregar(), datetime.now(timezone.utc))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Sem detalhes no log público: a mensagem poderia conter dados de alguém.
        sys.exit(f"falhou: {type(e).__name__}")
