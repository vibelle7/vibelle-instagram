"""Simulação completa, sem rede: python3 -m unittest discover testes"""
import contextlib, io, json, os, subprocess, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import despertar as d

RAIZ = os.path.join(os.path.dirname(__file__), "..")
AGORA = datetime(2027, 1, 10, 12, tzinfo=timezone.utc)
ts = lambda **k: (AGORA - timedelta(**k)).strftime("%Y-%m-%dT%H:%M:%S+0000")
d.PAUSA = 0


class Falso(d.Estado):
    salvos = 0

    def salvar(self):
        self.salvos += 1



class Fluxo(unittest.TestCase):
    def setUp(self):
        self.cfg = json.load(open(os.path.join(RAIZ, "despertar.json"), encoding="utf-8"))
        self.cfg.update(desde=ts(days=30), posts=["P"])
        self.coment, self.msgs, self.envios, self.erro = [], [], [], {}
        self.estado = Falso()
        for alvo, f in (("call", self.ler), ("enviar", self.enviar)):
            p = mock.patch.object(d, alvo, f); p.start(); self.addCleanup(p.stop)

    def ler(self, metodo, caminho, **k):
        self.assertEqual(metodo, "GET")
        if caminho.endswith("/comments"):
            return {"data": self.coment}
        return {"data": [{"messages": {"data": self.msgs}}]}

    def enviar(self, caminho, corpo):
        self.envios.append((caminho, corpo))
        if len(self.envios) in self.erro:
            raise self.erro[len(self.envios)]
        return {"recipient_id": "IG1", "message_id": "m"}

    def comenta(self, texto, id="C1", quem="ana", **k):
        self.coment.append({"id": id, "text": texto, "username": quem, "timestamp": ts(**(k or {"hours": 1}))})

    def responde(self, texto, **k):
        t = (AGORA + timedelta(minutes=1)).isoformat() if not k else ts(**k)
        self.msgs.insert(0, {"from": {"id": "IG1"}, "message": texto, "created_time": t})

    def rodar(self, depois=0):
        with contextlib.redirect_stdout(io.StringIO()) as s:
            d.rodar(self.cfg, self.estado, AGORA + timedelta(minutes=depois))
        for proibido in ("ana", "IG1", "C1"):
            self.assertNotIn(proibido, s.getvalue())

    def test_sequencia_inteira_e_sem_duplicar(self):
        self.comenta("DESPERTAR 🤍")
        self.rodar(); self.rodar()
        self.assertEqual(len(self.envios), 2)
        self.assertEqual(self.envios[0][1]["recipient"], {"comment_id": "C1"})
        self.assertEqual(self.envios[1], ("C1/replies", {"message": "Despertar é um bom começo, @ana. Te escrevi no direct, com carinho. A porta está aberta."}))
        self.responde("Quero!")
        self.rodar(2); self.rodar(3)
        self.assertEqual(len(self.envios), 6)
        urls = [e[1]["message"]["attachment"]["payload"]["url"][-11:] for e in self.envios[2:5]]
        self.assertEqual(urls, ["carta-1.jpg", "carta-2.jpg", "carta-3.jpg"])
        self.assertEqual(self.envios[5][1]["message"]["text"], self.cfg["fechamento"])

    def test_mesma_pessoa_duas_vezes(self):
        self.comenta("despertar"); self.comenta("Despertar", id="C2")
        self.rodar()
        self.assertEqual(len(self.envios), 2)

    def test_ja_respondido_por_ela_e_antigo(self):
        self.comenta("despertar"); self.coment[0]["replies"] = {"data": [{"username": d.NOS}]}
        self.comenta("despertar", id="C2", quem="bia", days=8)
        self.comenta("despertar", id="C3", quem=d.NOS)
        self.rodar()
        self.assertEqual(self.envios, [])

    def test_direct_recusado_nao_responde_em_publico(self):
        self.comenta("despertar"); self.erro = {1: d.Recusado("x")}
        self.rodar(); self.rodar()
        self.assertEqual(len(self.envios), 1)

    def test_carta_incerta_nao_repete(self):
        self.comenta("despertar"); self.rodar(); self.responde("sim")
        self.erro = {4: d.Incerto("timeout")}
        self.rodar(2); self.rodar(3)
        self.assertEqual(len(self.envios), 4)

    def test_resposta_livre_vai_para_ela(self):
        self.comenta("despertar"); self.rodar(); self.responde("não quero, parem")
        self.rodar(2); self.rodar(3)
        self.assertEqual(len(self.envios), 2)

    def test_palavra(self):
        for t in ("Despertar", "despertar!!", "DESPERTAR ❤️", "Oi, quero despertar", "Despertár por favor"):
            self.assertTrue(d.eh_despertar(t), t)
        for t in ("Que bobagem esse despertar", "despertar @amiga", "despertar www.x.com", "amei", "não quero despertar",
                  "despertador", "Despertar é golpe?", "", None):
            self.assertFalse(d.eh_despertar(t), t)

    def test_desligado_nao_faz_nada(self):
        with mock.patch.object(sys, "argv", ["despertar.py"]), contextlib.chdir(RAIZ), contextlib.redirect_stdout(io.StringIO()):
            d.main()
        self.assertEqual(self.envios, [])


class EstadoCifrado(unittest.TestCase):
    def test_ida_e_volta(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, IG_TOKEN="segredo-de-teste"):
            subprocess.run(["git", "init", "-q", "--bare", f"{t}/o"], check=True)
            subprocess.run(["git", "clone", "-q", f"{t}/o", f"{t}/c"], check=True, capture_output=True)
            with contextlib.chdir(f"{t}/c"):
                e = d.Estado().carregar(); e.dados["pessoas"]["1"] = {"usuario": "ana"}; e.salvar(); e.salvar()
                self.assertEqual(d.Estado().carregar().dados, e.dados)
                bruto = subprocess.run(["git", "show", f"FETCH_HEAD:estado.enc"], capture_output=True).stdout
                self.assertNotIn(b"ana", bruto)
                os.environ["IG_TOKEN"] = "outro"
                with self.assertRaises(Exception):
                    d.Estado().carregar()


if __name__ == "__main__":
    unittest.main()
