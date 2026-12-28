"""Simulação completa, sem rede: python3 -m unittest discover testes"""
import contextlib, io, json, os, subprocess, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import despertar as d

RAIZ = os.path.join(os.path.dirname(__file__), "..")
AGORA = datetime(2027, 1, 10, 12, tzinfo=timezone.utc)
ts = lambda **k: (AGORA - timedelta(**k)).strftime("%Y-%m-%dT%H:%M:%S+0000")


class Falso(d.Estado):
    salvos = 0

    def salvar(self):
        self.salvos += 1



class Fluxo(unittest.TestCase):
    def setUp(self):
        self.cfg = json.load(open(os.path.join(RAIZ, "despertar.json"), encoding="utf-8"))
        self.cfg.update(desde=ts(days=30), posts=["P"], comentario_publico="Texto aprovado.")
        self.coment, self.envios, self.erro = [], [], {}
        self.estado = Falso()
        for alvo, f in (("call", self.ler), ("enviar", self.enviar)):
            p = mock.patch.object(d, alvo, f); p.start(); self.addCleanup(p.stop)

    def ler(self, metodo, caminho, **k):
        self.assertEqual(metodo, "GET")
        if caminho.endswith("/comments"):
            return {"data": self.coment}
        self.fail("o robô não pode ler conversas")

    def enviar(self, caminho, corpo):
        self.envios.append((caminho, corpo))
        if len(self.envios) in self.erro:
            raise self.erro[len(self.envios)]
        return {"recipient_id": "IG1", "message_id": "m"}

    def comenta(self, texto, id="C1", quem="ana", **k):
        self.coment.append({"id": id, "text": texto, "username": quem, "timestamp": ts(**(k or {"hours": 1}))})

    def rodar(self):
        with contextlib.redirect_stdout(io.StringIO()) as s:
            n = d.rodar(self.cfg, self.estado, AGORA)
        for proibido in ("ana", "IG1", "C1"):
            self.assertNotIn(proibido, s.getvalue())
        return n

    def test_sequencia_inteira_e_sem_duplicar(self):
        self.comenta("DESPERTAR 🤍")
        self.rodar(); self.rodar()
        self.assertEqual(len(self.envios), 2)
        self.assertEqual(self.envios[0], ("C1/replies", {"message": "Texto aprovado."}))
        self.assertEqual(self.envios[1][1]["recipient"], {"comment_id": "C1"})
        self.assertEqual(self.envios[1][1]["message"], {"text": d.ABERTURA, "attachment": d.ARQUIVO})

    def test_texto_com_pdf_recusado_vai_so_o_pdf(self):
        self.comenta("despertar"); self.erro = {2: d.Recusado("x")}
        self.assertEqual(self.rodar()["falhas"], 0); self.rodar()
        self.assertEqual([c["message"] for _, c in self.envios[1:]], [
            {"text": d.ABERTURA, "attachment": d.ARQUIVO}, {"attachment": d.ARQUIVO}])

    def test_sem_novidade_nao_regrava(self):
        self.comenta("despertar"); self.rodar()
        antes = self.estado.salvos
        self.rodar()
        self.assertEqual(self.estado.salvos, antes)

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

    def test_direct_recusado_avisa_e_nao_repete(self):
        self.comenta("despertar"); self.erro = {2: d.Recusado("x"), 3: d.Recusado("x")}
        self.assertEqual([self.rodar()["falhas"], self.rodar()["falhas"]], [1, 0])
        self.assertEqual(len(self.envios), 3)

    def test_direct_incerto_nao_repete_nem_com_outro_comentario(self):
        self.comenta("despertar"); self.comenta("despertar", id="C2"); self.erro = {2: d.Incerto("timeout")}
        self.rodar(); self.rodar()
        self.assertEqual(len(self.envios), 2)

    def test_resposta_publica_falha_e_cartas_vao(self):
        self.comenta("despertar"); self.erro = {1: d.Recusado("x")}
        self.assertEqual(self.rodar()["falhas"], 1); self.rodar()
        self.assertEqual([c for c, _ in self.envios], ["C1/replies", f"{d.ME}/messages"])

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
                e = d.Estado().carregar(); e.dados["pessoas"].append("ana"); e.salvar(); e.salvar()
                self.assertEqual(d.Estado().carregar().dados, e.dados)
                bruto = subprocess.run(["git", "show", f"FETCH_HEAD:estado.enc"], capture_output=True).stdout
                self.assertNotIn(b"ana", bruto)
                os.environ["IG_TOKEN"] = "outro"
                with self.assertRaises(Exception):
                    d.Estado().carregar()


if __name__ == "__main__":
    unittest.main()
