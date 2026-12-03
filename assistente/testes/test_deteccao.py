"""Testes do motor com sinais simulados. Rodar: python -m unittest testes.test_deteccao (na pasta assistente)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from motor.deteccao import analisar, Sessao  # noqa: E402
from testes.simulador import gerar  # noqa: E402


def ids(r):
    return {a["id"] for a in r["alertas"]}


def mot(**kw):
    t = gerar("motor", **kw)
    t.update(estudo_id="mediano_motor", ponto="punho", sensibilidade="2 mV/div", varredura="2 ms/div",
             intensidade_mA=kw.get("_i", 25), temperatura_C=33)
    return t


class TestMotor(unittest.TestCase):
    def test_onda_boa(self):
        s = Sessao()
        t1 = mot(); t1["intensidade_mA"] = 20
        analisar(t1, s)
        t2 = mot(semente=2); t2["intensidade_mA"] = 26
        r = analisar(t2, s)
        self.assertEqual(r["veredito"], "PODE GUARDAR", r["alertas"])
        self.assertAlmostEqual(r["medidas"]["amplitude"], 8.0, delta=1.0)
        self.assertTrue(2.8 < r["medidas"]["latencia_inicio_ms"] < 4.0, r["medidas"])

    def test_60hz(self):
        r = analisar(mot(hz60_uV=300), Sessao())
        self.assertIn("ruido_60hz", ids(r))
        self.assertEqual(r["veredito"], "REFAZER")

    def test_positiva_inicial(self):
        r = analisar(mot(positiva_inicial=0.35), Sessao())
        self.assertIn("deflexao_inicial_positiva", ids(r))

    def test_nao_supramaximo(self):
        s = Sessao()
        a = mot(amp_uV=4000); a["intensidade_mA"] = 10
        analisar(a, s)
        b = mot(amp_uV=7000, semente=3); b["intensidade_mA"] = 15
        r = analisar(b, s)
        self.assertIn("nao_supramaximo", ids(r))

    def test_saturacao(self):
        r = analisar(mot(amp_uV=12000, limite_uV=9000), Sessao())
        self.assertIn("saturacao", ids(r))

    def test_artefato(self):
        r = analisar(mot(artefato_uV=30000, artefato_tau_ms=1.5), Sessao())
        self.assertIn("artefato_estimulo", ids(r))

    def test_temperatura(self):
        t = mot(); t["temperatura_C"] = 29
        self.assertIn("temperatura_baixa", ids(analisar(t, Sessao())))

    def test_queda_proximal(self):
        s = Sessao()
        a = mot(); a["intensidade_mA"] = 30
        analisar(a, s)
        b = mot(amp_uV=3000, lat_ms=8, dur_ms=30, semente=5); b.update(ponto="cotovelo", intensidade_mA=30, varredura="5 ms/div")
        r = analisar(b, s)
        self.assertIn("queda_proximal", ids(r))

    def test_ausente(self):
        r = analisar(mot(amp_uV=0.0), Sessao())
        self.assertIn("ausencia_resposta", ids(r))

    def test_patologica_tecnica_boa(self):
        s = Sessao()
        a = mot(amp_uV=2000, lat_ms=6.0); a.update(intensidade_mA=30, sensibilidade="500 µV/div")
        analisar(a, s)
        b = mot(amp_uV=2000, lat_ms=6.0, semente=7); b.update(intensidade_mA=38, sensibilidade="500 µV/div")
        r = analisar(b, s)
        self.assertEqual(r["veredito"], "PODE GUARDAR", r["alertas"])
        self.assertTrue(r["achados"])


class TestSensitivo(unittest.TestCase):
    def sen(self, **kw):
        t = gerar("sensitivo", amp_uV=kw.pop("amp_uV", 25), lat_ms=3.0, dur_ms=10, **kw)
        t.update(estudo_id="mediano_sensitivo", ponto="punho", sensibilidade="10 µV/div", varredura="1 ms/div", temperatura_C=33)
        return t

    def test_sensitivo_bom(self):
        s = Sessao()
        a = self.sen(); a["intensidade_mA"] = 12
        analisar(a, s)
        b = self.sen(semente=4); b["intensidade_mA"] = 15
        r = analisar(b, s)
        self.assertEqual(r["veredito"], "PODE GUARDAR", r["alertas"])

    def test_sensitivo_ruidoso(self):
        r = analisar(self.sen(amp_uV=5, ruido_uV=1.5), Sessao())
        self.assertTrue(ids(r) & {"snr_baixo_sensitivo", "ausencia_resposta"})

    def test_termo_poplitea_no_alerta(self):
        t = gerar("motor", hz60_uV=600)
        t.update(estudo_id="reflexo_h", tipo="motor", sensibilidade="2 mV/div", varredura="5 ms/div")
        r = analisar(t, Sessao())
        a = [x for x in r["alertas"] if x["id"] == "ruido_60hz"][0]
        self.assertTrue(a["termos"])


if __name__ == "__main__":
    unittest.main()
