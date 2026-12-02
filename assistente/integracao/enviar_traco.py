"""Manda um traçado para o Assistente Neuro+ (só biblioteca padrão).

Use de dentro do Neuro+ ou do live-runtime:
    from integracao.enviar_traco import enviar
    resposta = enviar(amostras_uV, fs=20000, pre_ms=2, estudo_id="mediano_motor", ponto="punho", intensidade_mA=25)
    print(resposta["analise"]["veredito"])

Ou pela linha de comando, com um arquivo .json ou .csv:
    python enviar_traco.py meu_traco.csv
"""
import json
import os
import sys
import urllib.request

URL = "http://127.0.0.1:%s/api/traco" % os.environ.get("NEUROPLUS_PORTA", "8765")


def enviar(amostras, fs=20000, pre_ms=0.0, estudo_id=None, ponto=None, **extras):
    corpo = {"amostras": [float(x) for x in amostras], "fs": fs, "pre_ms": pre_ms,
             "estudo_id": estudo_id, "ponto": ponto}
    corpo.update({k: v for k, v in extras.items() if v is not None})
    req = urllib.request.Request(URL, data=json.dumps(corpo).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    aqui = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, aqui)
    from servidor import ler_arquivo_traco
    t = ler_arquivo_traco(sys.argv[1])
    r = enviar(**t)
    a = r.get("analise", {})
    print(a.get("veredito"), "|", a.get("resumo"))
    for al in a.get("alertas", []):
        print("-", al["nivel"].upper(), al["alerta"])
