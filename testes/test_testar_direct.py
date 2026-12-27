import contextlib, io, os, sys, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import despertar as d
import testar_direct as t

AGORA = datetime(2027, 1, 10, 12, tzinfo=timezone.utc)


class Teste(unittest.TestCase):
    def rodar(self, comentarios, respostas, codigo="482731"):
        envios, fila = [], iter(respostas)

        def enviar(caminho, corpo):
            envios.append(corpo)
            r = next(fila)
            if isinstance(r, Exception):
                raise r

        estado = d.Estado()
        estado.salvar = lambda: None
        with mock.patch.object(t, "paginas", lambda *a, **k: iter([{"id": "P0"}, {"id": "P", "comments": {"data": comentarios}}])), \
                mock.patch.object(t, "enviar", enviar), contextlib.redirect_stdout(io.StringIO()) as s:
            r = t.testar(codigo, estado, AGORA)
        self.assertNotIn("teste_conta", s.getvalue())
        return r, envios

    def c(self, texto="482731", quem="teste_conta", minutos=5, id="C1"):
        return {"id": id, "text": texto, "username": quem,
                "timestamp": (AGORA - timedelta(minutes=minutos)).strftime("%Y-%m-%dT%H:%M:%S+0000")}

    def test_texto_e_cartas_aceitos(self):
        r, e = self.rodar([self.c(), self.c("Despertar", "outra", id="C2")], [None])
        self.assertEqual((r, len(e), e[0]["message"]["text"], len(e[0]["message"]["attachments"])), ("texto_e_cartas", 1, t.ABERTURA, 3))
        self.assertEqual(e[0]["recipient"], {"comment_id": "C1"})

    def test_recusa_vai_para_cartoes(self):
        r, e = self.rodar([self.c()], [d.Recusado("x"), None])
        cartoes = e[1]["message"]["attachment"]["payload"]["elements"]
        self.assertEqual((r, len(cartoes)), ("cartoes", 4))
        for c in cartoes:
            self.assertEqual(set(c), {"title", "subtitle", "image_url"})  # sem botão nem link
            self.assertLessEqual(max(len(c["title"]), len(c["subtitle"])), 80)

    def test_resposta_publica_so_depois_do_direct_e_uma_vez(self):
        estado, envios = d.Estado(), []
        estado.salvar = lambda: None
        with mock.patch.object(t, "paginas", lambda *a, **k: iter([{"id": "P", "comments": {"data": [self.c()]}}])), \
                mock.patch.object(t, "enviar", lambda *a: envios.append(a)), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                t.responder("482731", "Oi, @{usuario}.", estado, AGORA)
            estado.dados["testes"] = {"C1": {"texto_e_cartas": "ok"}}
            for _ in range(2):
                t.responder("482731", "Oi, @{usuario}.", estado, AGORA)
        self.assertEqual(envios, [("C1/replies", {"message": "Oi, @teste_conta."})])

    def test_incerto_para(self):
        r, e = self.rodar([self.c()], [d.Incerto("x")])
        self.assertEqual((r, len(e)), (None, 1))

    def test_nunca_age_sobre_outra_pessoa(self):
        for cs in ([self.c("Despertar")], [self.c(minutos=25 * 60)], [self.c(), self.c(id="C2")], [self.c(quem=d.NOS)]):
            with self.assertRaises(SystemExit):
                self.rodar(cs, [])
        with self.assertRaises(SystemExit):
            self.rodar([self.c("despertar")], [], codigo="despertar")


if __name__ == "__main__":
    unittest.main()
