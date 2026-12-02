"""Carrega a base de conhecimento (JSON) e monta textos com glossário e teclas."""
import json
import os
import re

PASTA_BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "base")


def _ler(nome):
    with open(os.path.join(PASTA_BASE, nome), encoding="utf-8") as f:
        return json.load(f)


class Base:
    def __init__(self):
        self.aparelho = _ler("aparelho.json")
        self.nervos = _ler("nervos.json")
        self.evocados = _ler("evocados.json")
        self.erros = _ler("erros.json")["erros"]
        self.glossario = _ler("glossario.json")["termos"]
        # termos mais longos primeiro para casar "fossa poplítea lateral" antes de "fossa poplítea"
        self._termos_ordenados = sorted(self.glossario.keys(), key=len, reverse=True)

    # ---------- estudos ----------
    def estudo(self, estudo_id):
        e = self.nervos["estudos"].get(estudo_id)
        if e is not None:
            return dict(e, id=estudo_id, grupo="conducao")
        e = self.evocados["estudos"].get(estudo_id)
        if e is not None:
            return dict(e, id=estudo_id, grupo="evocado", tipo="evocado")
        return None

    def lista_estudos(self):
        out = []
        for membro_id, m in self.nervos["membros"].items():
            for eid in m["ordem"]:
                e = self.nervos["estudos"][eid]
                out.append({"id": eid, "nome": e["nome"], "membro": membro_id, "tipo": e["tipo"]})
        for eid, e in self.evocados["estudos"].items():
            out.append({"id": eid, "nome": e["nome"], "membro": "evocados", "tipo": "evocado"})
        return out

    # ---------- teclas ----------
    def tecla(self, chave):
        t = self.aparelho["teclas"].get(chave)
        if t:
            nome = chave if chave.startswith("F") or chave in ("Z", "Esc", "Tab", "OK") else {
                "SIGMA": "Σ", "SERIE": "amarelo '...'", "UNICO": "amarelo '.'", "PLAY": "▶",
                "PAUSA": "⏸", "DUR_MAIS": "pulso ▲", "DUR_MENOS": "pulso ▼",
                "SETA_ESQ": "◀", "SETA_DIR": "▶ (seta)", "ONDA_RISCADA": "vermelha da onda riscada",
            }.get(chave, chave)
            return {"chave": chave, "nome": nome, "forma": t["forma"], "onde": t["posicao"],
                    "faz": t["funcao"], "confianca": t["confianca"]}
        b = self.aparelho["botoes_giratorios"].get(chave)
        if b:
            return {"chave": chave, "nome": "botão " + chave.lower(), "forma": "botão giratório branco",
                    "onde": b["posicao"], "faz": b["funcao"], "confianca": b["confianca"]}
        return None

    # ---------- glossário ----------
    def termos_no_texto(self, texto):
        achados = []
        baixo = texto.lower()
        usados = set()
        for termo in self._termos_ordenados:
            if len(termo) < 3:
                continue
            padrao = r"(?<![\wÀ-ÿ])" + re.escape(termo.lower()) + r"(?![\wÀ-ÿ])"
            if re.search(padrao, baixo):
                if any(termo.lower() in u for u in usados):
                    continue
                usados.add(termo.lower())
                g = self.glossario[termo]
                achados.append({"termo": termo, "leigo": g["leigo"], "achar": g["achar"]})
        return achados


_BASE = None


def base():
    global _BASE
    if _BASE is None:
        _BASE = Base()
    return _BASE
