import contextlib, io, os, sys, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import despertar as d
import testar_direct as t

AGORA = datetime(2027, 1, 10, 12, tzinfo=timezone.utc)


class Teste(unittest.TestCase):
    def rodar(self, comentarios, erros=None, codigo="Despertar", post="P", vezes=1):
        envios, estado = [], d.Estado()
        estado.salvar = lambda: None

        def enviar(caminho, corpo):
            envios.append((caminho, corpo))
            if len(envios) in (erros or {}):
                raise erros[len(envios)]

        def paginas(caminho, **k):
            if caminho.endswith("/media"):
                return iter([{"id": "P0", "permalink": "x/p/outro/"},
                             {"id": "P", "permalink": "x/p/teste/", "comments": {"data": comentarios}}])
            return iter(comentarios)

        with mock.patch.object(t, "paginas", paginas), mock.patch.object(t, "POST_TESTE", post), mock.patch.object(t, "enviar", enviar), \
                mock.patch.object(d, "enviar", enviar), contextlib.redirect_stdout(io.StringIO()) as s:
            for _ in range(vezes):
                r = t.testar(codigo, "Texto aprovado.", estado, AGORA)
        self.assertNotIn("teste_conta", s.getvalue())
        return r, envios

    def c(self, texto="Despertar", quem="teste_conta", minutos=5, id="C1"):
        return {"id": id, "text": texto, "username": quem,
                "timestamp": (AGORA - timedelta(minutes=minutos)).strftime("%Y-%m-%dT%H:%M:%S+0000")}

    ESPERADO = [("C1/replies", {"message": "Texto aprovado."}),
                (f"{d.ME}/messages", {"recipient": {"comment_id": "C1"}, "message": {"text": d.CONVITE}})]

    def test_palavra_no_post_de_teste_uma_vez_so(self):
        self.assertEqual(self.rodar([self.c()], vezes=2), (True, self.ESPERADO))

    def test_codigo_em_qualquer_post(self):
        self.assertEqual(self.rodar([self.c("482731"), self.c(id="C2")], codigo="482731", post="qualquer"), (True, self.ESPERADO))

    def test_incerto_nao_repete(self):
        r, e = self.rodar([self.c()], {2: d.Incerto("x")}, vezes=2)
        self.assertEqual((r, len(e)), (False, 2))

    def test_nunca_age_sobre_outra_pessoa(self):
        for cs, k in (([self.c()], {"post": "carrossel"}), ([self.c(minutos=100)], {}), ([self.c("482731", minutos=25 * 60)], {"codigo": "482731"}), ([self.c(), self.c(id="C2")], {}),
                      ([self.c(quem=d.NOS)], {}), ([self.c("Despertar é golpe?")], {}), ([self.c("oi")], {"codigo": "oi"})):
            with self.assertRaises(SystemExit):
                self.rodar(cs, **k)


if __name__ == "__main__":
    unittest.main()
