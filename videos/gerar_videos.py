"""Gera os vídeos por nervo do Assistente Neuro+ a partir da base (nervos.json).

Uso:
    python gerar_videos.py mediano_motor ulnar_motor     (só esses)
    python gerar_videos.py                               (todos, na ordem do membro)

Precisa de: Python 3.10+, Pillow, ffmpeg e piper-tts (voz em português, modelo em .producao/voz).
Cada vídeo vira <estudo_id>.mp4 nesta pasta e o app mostra na ficha do nervo.
"""
import io
import json
import math
import os
import re
import subprocess
import sys
import wave

from PIL import Image, ImageDraw, ImageFilter, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.join(AQUI, ".producao")
BASE = os.environ.get("NEUROPLUS_BASE", os.path.join(os.path.dirname(AQUI), "assistente", "base"))
sys.path.insert(0, os.path.join(os.path.dirname(AQUI), "assistente"))
from testes.simulador import gerar as gerar_onda  # noqa: E402

W, H, FPS = 1280, 720, 15
FONTE = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONTE_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_fontes = {}


def fonte(tam, negrito=False):
    k = (tam, negrito)
    if k not in _fontes:
        _fontes[k] = ImageFont.truetype(FONTE_B if negrito else FONTE, tam)
    return _fontes[k]


COR = {
    "fundo1": (14, 27, 48), "fundo2": (24, 54, 92), "texto": (245, 248, 252), "texto2": (178, 196, 220),
    "g1": (47, 128, 237), "g2": (155, 89, 216), "terra": (19, 160, 90), "choque": (240, 128, 32),
    "ajuste": (0, 168, 181), "onda": (90, 230, 140), "alerta": (226, 56, 56), "amarelo": (240, 196, 25),
    "abertura": (47, 128, 237), "pos": (230, 110, 150),
}

# ---------------------------------------------------------------- base
NERVOS = json.load(open(os.path.join(BASE, "nervos.json"), encoding="utf-8"))
EVOCADOS = json.load(open(os.path.join(BASE, "evocados.json"), encoding="utf-8"))
APARELHO = json.load(open(os.path.join(BASE, "aparelho.json"), encoding="utf-8"))

# centro de cada tecla na foto real do painel (.producao/painel.jpg, 600x1200), e raio
TECLAS_FOTO = {
    "F12": (340, 225, 26), "Z": (432, 235, 26), "F7": (334, 328, 26), "F6": (330, 418, 26),
    "F2": (68, 492, 26), "F3": (155, 497, 26), "F4": (240, 503, 26), "F5": (325, 507, 26),
    "VARREDURA": (440, 350, 62), "SENSIBILIDADE": (437, 530, 62), "INTENSIDADE": (390, 920, 66),
    "Esc": (80, 583, 38), "Tab": (180, 588, 42), "ONDA_RISCADA": (272, 592, 32),
    "SETA_ESQ": (78, 678, 36), "OK": (175, 672, 40), "SETA_DIR": (272, 680, 36), "JOYSTICK": (410, 710, 50),
    "SIGMA": (75, 773, 36), "SERIE": (170, 773, 36), "UNICO": (262, 778, 44),
    "PLAY": (70, 905, 38), "PAUSA": (158, 905, 40), "DUR_MAIS": (258, 860, 36), "DUR_MENOS": (258, 950, 36),
}
NOME_TECLA = {"VARREDURA": "botão de cima", "SENSIBILIDADE": "botão do meio", "INTENSIDADE": "botão de baixo",
              "UNICO": "amarelo grande", "SERIE": "amarelo pequeno", "SIGMA": "Σ", "PLAY": "▶", "PAUSA": "⏸",
              "DUR_MAIS": "pulso ▲", "DUR_MENOS": "pulso ▼", "JOYSTICK": "joystick", "ONDA_RISCADA": "onda riscada",
              "SETA_ESQ": "◀", "SETA_DIR": "▶ seta"}

REGRAS_TECLA = [
    (r"amarelo grande|amarelo ['\"]\.['\"]", "UNICO"), (r"amarelo pequeno|amarelo ['\"]\.\.\.['\"]", "SERIE"),
    (r"bot[ãa]o (?:girat[óo]rio )?(?:branco )?(?:de )?cima", "VARREDURA"),
    (r"bot[ãa]o (?:girat[óo]rio )?(?:branco )?do meio", "SENSIBILIDADE"),
    (r"bot[ãa]o (?:girat[óo]rio )?(?:branco )?(?:de )?baixo", "INTENSIDADE"),
    (r"\bvarredura\b", "VARREDURA"), (r"\bsensibilidade\b|\bdo meio\b", "SENSIBILIDADE"),
    (r"\bintensidade\b", "INTENSIDADE"),
    (r"pulso para cima", "DUR_MAIS"), (r"pulso para baixo", "DUR_MENOS"),
    (r"\bF12\b", "F12"), (r"\bF7\b", "F7"), (r"\bF6\b", "F6"), (r"\bF5\b", "F5"), (r"\bF4\b", "F4"),
    (r"\bF3\b", "F3"), (r"\bF2\b", "F2"), (r"(?<![\w-])Z(?![\w-])", "Z"), (r"Σ", "SIGMA"), (r"▶", "PLAY"),
    (r"⏸", "PAUSA"), (r"\bOK\b", "OK"), (r"\bEsc\b", "Esc"), (r"joystick", "JOYSTICK"),
]


def teclas_do_passo(txt):
    achadas = []
    for padrao, k in REGRAS_TECLA:
        for m in re.finditer(padrao, txt, re.I if k in ("VARREDURA", "SENSIBILIDADE", "INTENSIDADE", "JOYSTICK",
                                                         "UNICO", "SERIE", "DUR_MAIS", "DUR_MENOS") else 0):
            achadas.append((m.start(), k))
    vistas, saida = set(), []
    for _, k in sorted(achadas):
        if k not in vistas:
            vistas.add(k)
            saida.append(k)
    return saida


# ---------------------------------------------------------------- fala
TROCAS_FALA = [
    (r"\bFpz\b", "éfe pê zê"), (r"\bFz\b", "éfe zê"), (r"\bCz\b", "cê zê"), (r"\bOz\b", "ó zê"),
    (r"\bO([12])\b", r"ó \1"), (r"\bCP([34])\b", r"cê pê \1"), (r"\bC([34])'", r"cê \1 linha"),
    (r"\bPO([78])\b", r"pê ó \1"), (r"\bA([12])\b", r"a \1"), (r"\bM([12])\b", r"ême \1"),
    (r"\bN(\d+)\b", r"ene \1"), (r"\bP(\d+)\b", r"pê \1"), (r"\bC(\d)\b(?!-)", r"cê \1"),
    (r"(\d)\s*kΩ", r"\1 quilo-ohms"), (r"dB nHL", "decibéis"), (r"\bdB\b", "decibéis"),
    (r"cd/m²", "candelas por metro quadrado"), (r"(\d+(?:[.,]\d+)?)\s*µs\b", r"\1 microssegundos"),
    (r"\bPEV\b", "pê ê vê"), (r"\bPESS\b", "péss"), (r"\bPEATE\b", "pê ê a tê ê"), (r"\bECM\b", "esternocleidomastoideo"),
    (r"\bAPB\b", "abdutor curto do polegar"), (r"\bADM\b", "abdutor do dedo mínimo"),
    (r"\bFDI\b", "primeiro interósseo dorsal"), (r"\bEDB\b", "extensor curto dos dedos"),
    (r"\bAH\b", "abdutor do hálux"), (r"\bMCF\b", "metacarpofalângica"), (r"\bMTF\b", "metatarsofalângica"),
    (r"\bG1\b", "gê um"), (r"\bG2\b", "gê dois"), (r"\bF(\d+)\b", r"éfe \1"), (r"(?<![\w-])Z(?![\w-])", "zê"),
    (r"\bOK\b", "ô quê"), (r"Σ", "sigma"), (r"▶", "play"), (r"⏸", "pausa"), (r"Neuro-MEP\.NET", "Neuro Mép ponto net"),
    (r"Neuro-MEP-Micro", "Neuro Mép Micro"), (r"Neuro\+", "Neuro mais"),
    (r"(\d+(?:[.,]\d+)?)\s*mV/div", r"\1 milivolts por divisão"), (r"(\d+(?:[.,]\d+)?)\s*[µu]V/div", r"\1 microvolts por divisão"),
    (r"(\d+(?:[.,]\d+)?)\s*ms/div", r"\1 milissegundos por divisão"),
    (r"(\d+(?:[.,]\d+)?)\s*mA\b", r"\1 miliampères"), (r"(\d+(?:[.,]\d+)?)\s*ms\b", r"\1 milissegundos"),
    (r"(\d+(?:[.,]\d+)?)\s*mV\b", r"\1 milivolts"), (r"(\d+(?:[.,]\d+)?)\s*[µu]V\b", r"\1 microvolts"),
    (r"(\d+(?:[.,]\d+)?)\s*cm\b", r"\1 centímetros"), (r"(\d+(?:[.,]\d+)?)\s*mm\b", r"\1 milímetros"),
    (r"(\d+(?:[.,]\d+)?)\s*Hz\b", r"\1 hertz"), (r"(\d+(?:[.,]\d+)?)\s*kHz\b", r"\1 quilohertz"),
    (r"(\d+)\s*°C", r"\1 graus"), (r"(\d+)\s*%", r"\1 por cento"), (r"(\d)\.(\d)", r"\1 vírgula \2"),
    (r"(\d),(\d)", r"\1 vírgula \2"), (r"\bC(\d)-T(\d)", r"cê \1, tê \2"), (r"\bC(\d)-C(\d)", r"cê \1, cê \2"),
    (r"\bL(\d)-S(\d)", r"éle \1, ésse \2"), (r"\bL(\d)-L(\d)", r"éle \1, éle \2"), (r"\bS(\d)-S(\d)", r"ésse \1, ésse \2"),
    (r"\bvc\b", "velocidade de condução"), (r"\bVC\b", "velocidade de condução"), (r"['\"]", ""),
    (r"\s*/\s*", " ou "), (r"\(", ", "), (r"\)", ", "), (r"\s+,", ","), (r",\s*,", ","), (r",\s*\.", "."), (r"\.\s*\.", "."), (r"\s{2,}", " "),
]


def para_fala(t):
    t = str(t)
    for a, b in TROCAS_FALA:
        t = re.sub(a, b, t)
    return t.strip()


class Voz:
    def __init__(self):
        from piper import PiperVoice
        self.v = PiperVoice.load(os.path.join(PROD, "voz", "pt-br-edresson-low.onnx"))
        self.taxa = None

    def falar(self, texto):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            self.v.synthesize_wav(para_fala(texto), w)
        buf.seek(0)
        with wave.open(buf, "rb") as r:
            self.taxa = r.getframerate()
            return r.readframes(r.getnframes())  # 16 bits mono


# ---------------------------------------------------------------- desenho
def fundo(cor_cena):
    im = Image.new("RGB", (W, H), COR["fundo1"])
    d = ImageDraw.Draw(im)
    for y in range(H):
        f = y / H
        c = tuple(int(COR["fundo1"][i] * (1 - f) + COR["fundo2"][i] * f) for i in range(3))
        d.line([(0, y), (W, y)], fill=c)
    d.rectangle([0, 0, W, 8], fill=cor_cena)
    return im


def quebrar(txt, fnt, largura):
    linhas = []
    for par in str(txt).split("\n"):
        palavras, atual = par.split(), ""
        for p in palavras:
            teste = (atual + " " + p).strip()
            if fnt.getlength(teste) <= largura:
                atual = teste
            else:
                if atual:
                    linhas.append(atual)
                atual = p
        linhas.append(atual)
    return linhas


def texto_bloco(d, xy, txt, tam, cor, largura, negrito=False, espaco=1.25, max_linhas=None):
    fnt = fonte(tam, negrito)
    linhas = quebrar(txt, fnt, largura)
    if max_linhas and len(linhas) > max_linhas:
        linhas = linhas[:max_linhas]
        linhas[-1] = linhas[-1].rstrip(".,;") + "..."
    x, y = xy
    for ln in linhas:
        d.text((x, y), ln, font=fnt, fill=cor)
        y += int(tam * espaco)
    return y


def ajustar_tam(txt, largura, altura, tam_max, tam_min=18, negrito=False, espaco=1.25):
    tam = tam_max
    while tam > tam_min:
        if len(quebrar(txt, fonte(tam, negrito), largura)) * tam * espaco <= altura:
            return tam
        tam -= 2
    return tam_min


def selo(d, cx, cy, r, cor, rotulo, tam=None):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=cor, outline=(255, 255, 255), width=5)
    tam = tam or int(r * 0.7)
    f = fonte(tam, True)
    d.text((cx, cy), rotulo, font=f, fill=(255, 255, 255), anchor="mm")


def cabecalho(d, secao, cor, nome_estudo):
    d.rounded_rectangle([40, 30, 40 + fonte(26, True).getlength(secao) + 40, 78], 22, fill=cor)
    d.text((60, 54), secao, font=fonte(26, True), fill=(255, 255, 255), anchor="lm")
    d.text((W - 40, 54), nome_estudo, font=fonte(24), fill=COR["texto2"], anchor="rm")


def regua(d, x, y, larg, cm_total, progresso, cor):
    """Fita métrica que se estende até a distância."""
    d.rounded_rectangle([x, y, x + larg, y + 54], 8, fill=(250, 214, 60))
    ate = x + int(larg * progresso)
    for i in range(int(cm_total) + 1):
        xi = x + int(larg * i / max(cm_total, 1))
        if xi > ate:
            break
        h = 26 if i % 5 == 0 else 14
        d.line([(xi, y), (xi, y + h)], fill=(30, 30, 30), width=2)
        if i % 5 == 0 or cm_total <= 10:
            d.text((xi + 3, y + 28), str(i), font=fonte(16, True), fill=(30, 30, 30))
    d.rectangle([ate, y - 6, ate + 4, y + 60], fill=cor)


def cm_da_medida(txt):
    m = re.search(r"(\d+(?:[.,]\d+)?)(?:\s*a\s*(\d+(?:[.,]\d+)?))?\s*cm", str(txt))
    if not m:
        return None
    a = float(m.group(1).replace(",", "."))
    b = float(m.group(2).replace(",", ".")) if m.group(2) else a
    return (a + b) / 2


_fotos = {}


def foto(nome):
    if nome not in _fotos:
        _fotos[nome] = Image.open(os.path.join(PROD, nome)).convert("RGB")
    return _fotos[nome]


def ken_burns(im, caixa, t):
    """Recorte que aproxima devagar (0 <= t <= 1)."""
    x0, y0, x1, y1 = caixa
    bw, bh = x1 - x0, y1 - y0
    zoom = 1.0 + 0.10 * t
    sw, sh = im.width / zoom, im.height / zoom
    alvo = bw / bh
    if sw / sh > alvo:
        sw = sh * alvo
    else:
        sh = sw / alvo
    cx, cy = im.width / 2, im.height * (0.45 + 0.05 * t)
    rec = im.crop((int(cx - sw / 2), int(max(0, cy - sh / 2)), int(cx + sw / 2), int(max(0, cy - sh / 2) + sh)))
    return rec.resize((bw, bh), Image.BILINEAR)


def painel_com_teclas(teclas, t, alt=600):
    p = foto("painel.jpg").copy()
    d = ImageDraw.Draw(p, "RGBA")
    pulso = 0.5 + 0.5 * math.sin(t * 2 * math.pi * 1.4)
    for i, k in enumerate(teclas):
        if k not in TECLAS_FOTO:
            continue
        x, y, r = TECLAS_FOTO[k]
        rr = r + 8 + int(8 * pulso)
        d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=(255, 40, 40, 255), width=9)
        d.ellipse([x - rr - 10, y - rr - 10, x + rr + 10, y + rr + 10], outline=(255, 40, 40, int(90 * pulso)), width=6)
        if len(teclas) > 1:
            selo(d, x + rr, y - rr, 22, (255, 40, 40), str(i + 1), 24)
    esc = alt / p.height
    return p.resize((int(p.width * esc), alt), Image.BILINEAR)


def onda_simulada(estudo):
    tipo = estudo["tipo"]
    oe = estudo.get("onda_esperada", {})
    lat = sum(oe.get("latencia_ms", [3, 4])) / 2
    if tipo == "motor":
        amp = 1000 * min(max(oe.get("amplitude_mV", [5, 10])[0] * 1.6, 3), 12)
        g = gerar_onda("motor", fs=10000, dur_ms=20, pre_ms=2, lat_ms=lat, amp_uV=amp, ruido_uV=8, semente=3)
    else:
        a = oe.get("amplitude_uV", [15, 40])
        amp = max(a[0] * 1.8, 12)
        g = gerar_onda("sensitivo", fs=10000, dur_ms=10, pre_ms=1, lat_ms=lat, amp_uV=amp, ruido_uV=0.5, semente=3)
    return g, lat, amp


def tela_onda(estudo, prog, mostrar_marcas):
    """Tela escura parecida com o Neuro-MEP.NET, com a onda sendo desenhada."""
    larg, alt = 700, 430
    im = Image.new("RGB", (larg, alt), (8, 16, 24))
    d = ImageDraw.Draw(im)
    for i in range(11):
        x = int(i * larg / 10)
        d.line([(x, 0), (x, alt)], fill=(32, 52, 66), width=1)
    for j in range(9):
        y = int(j * alt / 8)
        d.line([(0, y), (larg, y)], fill=(32, 52, 66), width=1)
    g, lat, amp = onda_simulada(estudo)
    a = g["amostras"]
    fs, pre = g["fs"], g["pre_ms"]
    dur = len(a) * 1000.0 / fs
    sens = amp / 3.2
    y0 = int(alt * 0.68)
    pts = []
    n = max(2, int(len(a) * prog))
    for i in range(0, n, 2):
        x = i * larg / len(a)
        y = y0 + a[i] / sens * (alt / 8)
        pts.append((x, max(2, min(alt - 2, y))))
    xchoque = pre / dur * larg
    d.line([(xchoque, 0), (xchoque, alt)], fill=(226, 56, 56), width=2)
    if len(pts) > 1:
        d.line(pts, fill=COR["onda"], width=4, joint="curve")
    if mostrar_marcas:
        xl = (pre + lat) / dur * larg
        d.line([(xl, y0 - 40), (xl, y0 + 40)], fill=(255, 220, 60), width=4)
        d.text((xl + 8, y0 + 22), "início %s ms" % br("%.1f" % lat), font=fonte(22, True), fill=(255, 220, 60))
        ymin = min(p[1] for p in pts)
        d.line([(xl + 60, ymin), (xl + 60, y0)], fill=(120, 200, 255), width=3)
        d.text((xl + 70, (ymin + y0) / 2 - 12), "altura", font=fonte(22, True), fill=(120, 200, 255))
    cfg = estudo.get("config", {})
    d.text((10, 8), "%s  ·  %s" % (cfg.get("sensibilidade", ""), cfg.get("varredura", "")), font=fonte(18), fill=COR["texto2"])
    return im


# ---------------------------------------------------------------- roteiro
def br(x):
    return str(x).replace(".", ",")


def frase_catodo(c):
    c = (c or "").lower()
    if c.startswith("prox"):
        return "A ponta preta da caneta, que é o polo negativo, fica virada para o corpo."
    if c:
        return "A ponta preta da caneta, que é o polo negativo, fica virada para o eletrodo G1. Para lembrar: Preto Perto."
    return ""


def nome_curto(eid):
    e = NERVOS["estudos"].get(eid)
    return e["nome"] if e else eid


def roteiro(eid):
    e = NERVOS["estudos"][eid]
    membro = NERVOS["membros"][e["membro"]]
    ordem = membro["ordem"]
    pos = ordem.index(eid) + 1 if eid in ordem else 1
    prox = ordem[pos] if pos < len(ordem) else None
    cenas = []
    para_que = e.get("para_que") or ("Ver se o músculo tem sinais de nervo machucado e como estão as unidades motoras." if e["tipo"] == "agulha" else "")
    lado = "braço" if e["membro"] == "superior" else "perna"
    do_lado = "do braço" if e["membro"] == "superior" else "da perna"
    no_lado = "no braço" if e["membro"] == "superior" else "na perna"
    tipo_nome = {"motor": "motor", "sensitivo": "sensitivo", "onda_f": "da onda F", "reflexo_h": "do reflexo H",
                 "agulha": "de agulha"}.get(e["tipo"], "")

    cenas.append(dict(tipo="abertura", secao="Exame %d de %d %s" % (pos, len(ordem), do_lado), cor=COR["abertura"],
                      titulo=e["nome"], texto=para_que, extra=e.get("mnemonico"),
                      fala="%s. %s Este é o exame %s, número %d de %d %s. %s" % (
                          e["nome"], para_que, tipo_nome, pos, len(ordem), no_lado,
                          ("Para lembrar: " + e["mnemonico"] + ".") if e.get("mnemonico") else "")))
    if e.get("aviso"):
        cenas.append(dict(tipo="alerta", secao="Atenção", cor=COR["alerta"], titulo="Ato médico", texto=e["aviso"],
                          fala=e["aviso"]))
    temp = membro.get("temperatura", {})
    cenas.append(dict(tipo="posicao", secao="Antes de começar", cor=COR["pos"], titulo="Paciente e pele",
                      texto=membro["posicao_paciente"],
                      extra="Pele quente: no mínimo %s °C no %s." % (temp.get("minima_C", 32), temp.get("onde", "membro")),
                      fala="%s A pele tem que estar quente: no mínimo %s graus no %s. Se estiver fria, aqueça com bolsa morna antes. Limpe a pele com álcool." % (
                          membro["posicao_paciente"], temp.get("minima_C", 32), temp.get("onde", "membro"))))

    if e.get("eletrodo_tipo"):
        cenas.append(dict(tipo="foto", secao="Material", cor=COR["ajuste"], titulo="Eletrodo", texto=e["eletrodo_tipo"],
                          img="aparelho_mesa.jpg", fala="Material: " + e["eletrodo_tipo"] + "."))

    el = e.get("eletrodos", {})
    explica = {"G1": "O G1 é o eletrodo ativo, o que escuta o músculo ou o nervo.",
               "G2": "O G2 é o eletrodo de referência.",
               "terra": "O terra é o fio que tira o chiado da tomada. Ele fica sempre entre o choque e o registro."}
    for k, cor in (("G1", COR["g1"]), ("G2", COR["g2"]), ("terra", COR["terra"])):
        v = el.get(k)
        if not v:
            continue
        rot = "TERRA" if k == "terra" else k
        cenas.append(dict(tipo="eletrodo", secao="Onde colar o " + ("terra" if k == "terra" else k), cor=cor, rotulo=rot,
                          titulo=v["anatomico"], texto=v["leigo"], extra=v.get("medida"),
                          fala="%s Ele vai no %s. Em palavras simples: %s. Com a fita métrica: %s" % (
                              explica[k], v["anatomico"], v["leigo"], v.get("medida", ""))))
    if not el and isinstance(e.get("terra"), str):
        cenas.append(dict(tipo="eletrodo", secao="Onde colar o terra", cor=COR["terra"], rotulo="TERRA",
                          titulo="Terra", texto=e["terra"], extra=None,
                          fala="O terra é o fio que tira o chiado da tomada. " + e["terra"]))

    for s in e.get("estimulos", []):
        cenas.append(dict(tipo="eletrodo", secao="Onde dar o choque: " + s["id"].replace("_", " "), cor=COR["choque"],
                          rotulo="⚡", titulo=s["anatomico"], texto=s["leigo"], extra=s.get("medida"),
                          rodape=frase_catodo(s.get("catodo")),
                          fala="Agora o choque no %s. O ponto é o %s. Ou seja: %s. Medida: %s %s" % (
                              s["id"].replace("_", " "), s["anatomico"], s["leigo"], s.get("medida", ""),
                              frase_catodo(s.get("catodo")))))

    for m in e.get("musculos", []):
        cenas.append(dict(tipo="musculo", secao="Músculo %s" % m["id"], cor=COR["g1"], titulo=m["nome"],
                          texto="Onde: " + m["local"], extra="Para ativar: " + m.get("ativar", ""),
                          rodape="Nervo %s, raízes %s. Profundidade: %s mm." % (m.get("nervo", ""), m.get("raizes", ""), m.get("profundidade_mm", "")),
                          fala="%s. Nervo %s. Onde: %s Para ativar: %s Profundidade de %s milímetros." % (
                              m["nome"], m.get("nervo", ""), m["local"], m.get("ativar", ""), m.get("profundidade_mm", ""))))

    cfg = e.get("config", {})
    if cfg:
        linhas = []
        nomes = {"sensibilidade": "Sensibilidade (botão do meio)", "varredura": "Varredura (botão de cima)",
                 "passa_alta_Hz": "Filtro passa-alta", "passa_baixa_Hz": "Filtro passa-baixa", "duracao_ms": "Duração do pulso",
                 "intensidade_inicial_mA": "Choque inicial", "intensidade_tipica_supramaxima_mA": "Choque forte costuma ser",
                 "intensidade_max_mA": "Choque máximo", "promediacoes": "Somas (Σ)"}
        un = {"passa_alta_Hz": " Hz", "passa_baixa_Hz": " Hz", "duracao_ms": " ms", "intensidade_inicial_mA": " mA",
              "intensidade_tipica_supramaxima_mA": " mA", "intensidade_max_mA": " mA"}
        for k, v in cfg.items():
            if isinstance(v, dict):
                for k2, v2 in v.items():
                    linhas.append("%s, %s: %s" % (k.capitalize(), k2, v2))
            elif k in nomes:
                linhas.append("%s: %s%s" % (nomes[k], str(v).replace(".", ","), un.get(k, "")))
        cenas.append(dict(tipo="ajuste", secao="Ajuste do aparelho", cor=COR["ajuste"], titulo="Valores", linhas=linhas[:8],
                          teclas=["VARREDURA", "SENSIBILIDADE"],
                          fala="Ajuste do aparelho. " + ". ".join(linhas[:6]) + "."))

    for i, p in enumerate(e.get("teclas_passo_a_passo", [])):
        cenas.append(dict(tipo="passo", secao="Passo %d nas teclas" % (i + 1), cor=COR["ajuste"], titulo="Passo %d" % (i + 1),
                          texto=p, teclas=teclas_do_passo(p), fala="Passo %d. %s" % (i + 1, p)))

    if e["tipo"] in ("motor", "sensitivo") and e.get("onda_esperada"):
        oe = e["onda_esperada"]
        lat = oe.get("latencia_ms", [0, 0])
        n = e.get("normal", {})
        if e["tipo"] == "motor":
            txt = "Começa para CIMA, entre %s e %s ms. Altura de pelo menos %s mV." % (
                br(lat[0]), br(lat[1]), br(n.get("amplitude_min_mV", oe.get("amplitude_mV", ["?"])[0])))
        else:
            txt = "Onda pequena e rápida, pico entre %s e %s ms. Altura de pelo menos %s µV." % (
                br(lat[0]), br(lat[1]), br(n.get("amplitude_min_uV", oe.get("amplitude_uV", ["?"])[0])))
        cenas.append(dict(tipo="onda", secao="Como a onda deve ficar", cor=COR["onda"], titulo="Onda certa", texto=txt,
                          extra="Choque forte o bastante: aumente até a onda parar de crescer e suba mais 20 a 30%.",
                          fala="A onda certa é assim. %s Duas ondas iguais seguidas: pode guardar." % txt))

    for a in (e.get("armadilhas") or [])[:3]:
        cenas.append(dict(tipo="alerta", secao="Cuidado", cor=COR["alerta"], titulo="Erro comum", texto=a, fala="Cuidado. " + a))

    fim = "Pronto. Guarde a onda com OK."
    if prox:
        fim += " Depois aperte F12 e vá para o próximo: %s." % nome_curto(prox)
    else:
        fim += " Este foi o último exame %s." % do_lado
    cenas.append(dict(tipo="fim", secao="Fim", cor=COR["abertura"], titulo="Pronto!", texto=fim, teclas=["OK", "F12"] if prox else ["OK"],
                      fala=fim))
    return e, cenas


NOMES_ONDA = {"I": "onda um", "II": "onda dois", "III": "onda três", "IV": "onda quatro", "V": "onda cinco"}
ROT_EVO = {"ativo": ("ATIVO", "g1"), "referencia": ("REF", "g2"), "terra": ("TERRA", "terra"), "erb": ("ERB", "g1"),
           "cervical": ("NUCA", "g2"), "cortical": ("CABEÇA", "ajuste"), "poplitea": ("JOELHO", "g1"),
           "lombar": ("LOMBAR", "g2")}


ACENTOS = {"referencia": "referência", "frequencia": "frequência", "duracao": "duração", "catodo": "cátodo",
           "luminancia": "luminância", "oculos": "óculos", "distancia": "distância", "mascaramento": "mascaramento",
           "poplitea": "poplítea", "diferenca": "diferença", "latencia": "latência", "olho": "olho"}


def acentuar(k):
    return " ".join(ACENTOS.get(w, w) for w in k.replace("_", " ").split())


def roteiro_evocado(eid):
    ev = EVOCADOS["estudos"][eid]
    ordem = list(EVOCADOS["estudos"])
    pos = ordem.index(eid) + 1
    prox = ordem[pos] if pos < len(ordem) else None
    cenas = [dict(tipo="abertura", secao="Potencial evocado %d de %d" % (pos, len(ordem)), cor=COR["abertura"],
                  titulo=ev["nome"], texto=ev.get("para_que", ""), extra=None,
                  fala="%s. %s Este é o potencial evocado número %d de %d." % (ev["nome"], ev.get("para_que", ""), pos, len(ordem)))]
    cenas.append(dict(tipo="posicao", secao="Antes de começar", cor=COR["pos"], titulo="Pele e pasta",
                      texto=EVOCADOS.get("preparo_pele", ""), extra="Impedância abaixo de 5 kΩ em todos os eletrodos.",
                      fala=EVOCADOS.get("preparo_pele", "")))
    if "pev" in eid or "peate" in eid:
        cenas.append(dict(tipo="posicao", secao="Medir a cabeça", cor=COR["pos"], titulo="Medida 10-20 com a fita",
                          texto=EVOCADOS.get("medida_10_20", ""), extra=None, fala=EVOCADOS.get("medida_10_20", "")))
    if ev.get("eletrodo_tipo"):
        cenas.append(dict(tipo="foto", secao="Material", cor=COR["ajuste"], titulo="Eletrodo", texto=ev["eletrodo_tipo"],
                          img="aparelho_mesa.jpg", fala="Material: " + ev["eletrodo_tipo"] + "."))
    for k, v in (ev.get("eletrodos") or {}).items():
        if k == "opcionais" or not isinstance(v, dict):
            continue
        rot, c = ROT_EVO.get(k, (k[:6].upper(), "g1"))
        cenas.append(dict(tipo="eletrodo", secao="Onde colar: " + acentuar(k), cor=COR[c], rotulo=rot,
                          titulo=v.get("pos", ""), texto=v.get("leigo", ""), extra=v.get("medida") or None,
                          fala="Eletrodo %s. Vai em %s. Em palavras simples: %s. %s" % (
                              acentuar(k), v.get("pos", ""), v.get("leigo", ""), v.get("medida", ""))))
    est = ev.get("estimulo") or {}
    if est:
        linhas = ["%s: %s" % (acentuar(a).capitalize(), str(b).replace(".", ",") if isinstance(b, float) else b)
                  for a, b in est.items()]
        cenas.append(dict(tipo="lista", secao="O estímulo", cor=COR["choque"], titulo="Como estimular", linhas=linhas[:8],
                          img="aparelho_tela.jpg", fala="O estímulo. " + ". ".join(linhas[:8]) + "."))
        if est.get("catodo"):
            cenas[-1]["fala"] += " " + frase_catodo(est["catodo"])
    cfg = ev.get("config") or {}
    if cfg:
        nomes = {"sensibilidade": "Sensibilidade (botão do meio)", "varredura": "Varredura (botão de cima)",
                 "passa_alta_Hz": "Filtro passa-alta", "passa_baixa_Hz": "Filtro passa-baixa", "notch": "Filtro de rede",
                 "promediacoes": "Somas (Σ)", "replicas": "Réplicas"}
        un = {"passa_alta_Hz": " Hz", "passa_baixa_Hz": " Hz"}
        linhas = ["%s: %s%s" % (nomes.get(a, a.replace("_", " ")), str(b).replace(".", ","), un.get(a, ""))
                  for a, b in cfg.items() if not isinstance(b, dict)]
        cenas.append(dict(tipo="ajuste", secao="Ajuste do aparelho", cor=COR["ajuste"], titulo="Valores", linhas=linhas[:8],
                          teclas=["VARREDURA", "SENSIBILIDADE"], fala="Ajuste do aparelho. " + ". ".join(linhas[:7]) + "."))
    for i, p in enumerate(ev.get("teclas_passo_a_passo", [])):
        cenas.append(dict(tipo="passo", secao="Passo %d nas teclas" % (i + 1), cor=COR["ajuste"], titulo="Passo %d" % (i + 1),
                          texto=p, teclas=teclas_do_passo(p), fala="Passo %d. %s" % (i + 1, p)))
    ondas = ev.get("ondas") or {}
    if ondas:
        linhas = ["%s: %s" % (a, b) for a, b in ondas.items()]
        cenas.append(dict(tipo="lista", secao="As ondas", cor=COR["onda"], titulo="O que marcar", linhas=linhas,
                          img="aparelho_tela.jpg",
                          fala="As ondas que você vai marcar. " + ". ".join("%s: %s" % (NOMES_ONDA.get(a, a), b) for a, b in ondas.items()) + "."))
    nor = ev.get("normal") or {}
    if nor:
        linhas = ["%s: %s" % (acentuar(a.replace("_ms", "")).capitalize(), b) for a, b in nor.items() if a != "fonte"]
        cenas.append(dict(tipo="lista", secao="Valores normais", cor=COR["onda"], titulo="Normal é", linhas=linhas,
                          img="aparelho_tela.jpg", rodape=("Fonte: " + nor["fonte"]) if nor.get("fonte") else None,
                          fala="Valores normais. " + ". ".join(linhas) + ". Sempre faça duas réplicas que se sobreponham."))
    for a in (ev.get("armadilhas") or [])[:3]:
        cenas.append(dict(tipo="alerta", secao="Cuidado", cor=COR["alerta"], titulo="Erro comum", texto=a, fala="Cuidado. " + a))
    fim = "Pronto. Guarde com OK."
    if prox:
        fim += " Depois aperte F12 e vá para o próximo: %s." % EVOCADOS["estudos"][prox]["nome"]
    else:
        fim += " Este foi o último potencial evocado."
    cenas.append(dict(tipo="fim", secao="Fim", cor=COR["abertura"], titulo="Pronto!", texto=fim,
                      teclas=["OK", "F12"] if prox else ["OK"], fala=fim))
    return ev, cenas


# ---------------------------------------------------------------- render
def render(cena, t, nome_estudo):
    """t vai de 0 a 1 ao longo da cena."""
    im = fundo(cena["cor"])
    d = ImageDraw.Draw(im, "RGBA")
    cabecalho(d, cena["secao"], cena["cor"], nome_estudo)
    tp = cena["tipo"]
    surge = min(1.0, t * 6)

    if tp in ("abertura", "posicao", "foto", "fim"):
        img = {"abertura": "aparelho_mesa.jpg", "posicao": "aparelho_tela.jpg", "foto": cena.get("img", "aparelho_mesa.jpg"),
               "fim": "painel.jpg"}[tp]
        if tp == "fim":
            p = painel_com_teclas(cena.get("teclas", []), t, 600)
            im.paste(p, (70, 100))
            xt = 70 + p.width + 50
        else:
            kb = ken_burns(foto(img), (60, 100, 500, 680), t)
            im.paste(kb, (60, 100))
            d.rectangle([60, 100, 500, 680], outline=cena["cor"], width=4)
            xt = 540
        larg = W - xt - 50
        tam = ajustar_tam(cena["titulo"], larg, 150, 56, 30, True, 1.15)
        y = texto_bloco(d, (xt, 120), cena["titulo"], tam, COR["texto"], larg, True, 1.15)
        y = texto_bloco(d, (xt, y + 20), cena["texto"], ajustar_tam(cena["texto"], larg, 270, 34, 20), COR["texto"], larg)
        if cena.get("extra") and t > 0.25:
            d.rounded_rectangle([xt, y + 20, W - 50, y + 20 + 90], 14, fill=(255, 255, 255, 30))
            texto_bloco(d, (xt + 18, y + 34), cena["extra"], 26, COR["amarelo"], larg - 36, True, max_linhas=2)

    elif tp == "eletrodo":
        cx, cy = 260, 300
        r = int(130 * (0.6 + 0.4 * surge))
        d.ellipse([cx - r - 18, cy - r - 18, cx + r + 18, cy + r + 18], fill=cena["cor"] + (60,))
        selo(d, cx, cy, r, cena["cor"], cena["rotulo"], 72 if len(cena["rotulo"]) <= 2 else 46)
        cm = cm_da_medida(cena.get("extra"))
        if cm:
            prog = min(1.0, max(0.0, (t - 0.35) / 0.4))
            regua(d, 60, 520, 400, max(cm, 1), prog, cena["cor"])
            d.text((260, 610), br("%g cm" % cm) if prog >= 1 else "", font=fonte(40, True), fill=COR["amarelo"], anchor="mm")
        xt, larg = 520, W - 520 - 50
        d.text((xt, 110), "NOME NO LIVRO", font=fonte(20, True), fill=COR["texto2"])
        y = texto_bloco(d, (xt, 138), cena["titulo"], ajustar_tam(cena["titulo"], larg, 130, 34, 22, True), COR["texto"], larg, True)
        d.text((xt, y + 16), "EM PALAVRAS SIMPLES", font=fonte(20, True), fill=COR["texto2"])
        y = texto_bloco(d, (xt, y + 44), cena["texto"], ajustar_tam(cena["texto"], larg, 150, 38, 22, True), cena["cor"] if cena["cor"] != COR["g1"] else (120, 180, 255), larg, True)
        if cena.get("extra"):
            d.text((xt, y + 16), "COM A FITA MÉTRICA", font=fonte(20, True), fill=COR["texto2"])
            y = texto_bloco(d, (xt, y + 44), cena["extra"], ajustar_tam(cena["extra"], larg, 110, 28, 18), COR["amarelo"], larg)
        if cena.get("rodape"):
            d.rounded_rectangle([xt - 10, y + 14, W - 40, y + 14 + 80], 12, fill=(0, 0, 0, 90))
            texto_bloco(d, (xt + 6, y + 26), cena["rodape"], 22, COR["texto"], larg - 20, max_linhas=2)

    elif tp == "musculo":
        selo(d, 260, 300, int(120 * (0.6 + 0.4 * surge)), cena["cor"], cena["secao"].split()[-1], 44)
        xt, larg = 520, W - 570
        y = texto_bloco(d, (xt, 120), cena["titulo"], 44, COR["texto"], larg, True)
        y = texto_bloco(d, (xt, y + 20), cena["texto"], ajustar_tam(cena["texto"], larg, 180, 32, 20), COR["texto"], larg)
        y = texto_bloco(d, (xt, y + 20), cena["extra"], 28, COR["amarelo"], larg, True)
        texto_bloco(d, (xt, y + 20), cena["rodape"], 24, COR["texto2"], larg)

    elif tp in ("ajuste", "passo"):
        p = painel_com_teclas(cena.get("teclas", []), t, 600)
        im.paste(p, (70, 100))
        xt = 70 + p.width + 50
        larg = W - xt - 50
        if tp == "ajuste":
            y = 120
            for i, ln in enumerate(cena["linhas"]):
                if t * len(cena["linhas"]) * 1.4 < i:
                    break
                d.rounded_rectangle([xt, y, W - 50, y + 56], 12, fill=(255, 255, 255, 28))
                d.text((xt + 16, y + 28), ln, font=fonte(ajustar_tam(ln, larg - 30, 40, 26, 16), True), fill=COR["texto"], anchor="lm")
                y += 66
        else:
            y = texto_bloco(d, (xt, 120), cena["titulo"], 52, COR["amarelo"], larg, True)
            y = texto_bloco(d, (xt, y + 24), cena["texto"], ajustar_tam(cena["texto"], larg, 300, 36, 20), COR["texto"], larg)
            nomes = [NOME_TECLA.get(k, k) for k in cena.get("teclas", [])]
            if nomes:
                d.text((xt, y + 30), "Tecla: " + ", ".join(nomes), font=fonte(28, True), fill=(255, 90, 90))

    elif tp == "lista":
        kb = ken_burns(foto(cena.get("img", "aparelho_tela.jpg")), (60, 100, 420, 660), t)
        im.paste(kb, (60, 100))
        d.rectangle([60, 100, 420, 660], outline=cena["cor"], width=4)
        xt = 460
        larg = W - xt - 50
        y = texto_bloco(d, (xt, 104), cena["titulo"], 40, cena["cor"], larg, True) + 6
        n = len(cena["linhas"])
        alt_disp = (H - 60 - y) - (40 if cena.get("rodape") else 0)
        tam = 24 if n <= 5 else 20
        for i, ln in enumerate(cena["linhas"]):
            if t * n * 1.4 < i:
                break
            linhas = quebrar(ln, fonte(tam, True), larg - 30)[:3]
            h = len(linhas) * int(tam * 1.25) + 16
            if y + h > 100 + 60 + alt_disp + 40:
                break
            d.rounded_rectangle([xt, y, W - 50, y + h], 12, fill=(255, 255, 255, 28))
            texto_bloco(d, (xt + 14, y + 8), "\n".join(linhas), tam, COR["texto"], larg - 30, True)
            y += h + 8
        if cena.get("rodape"):
            d.text((xt, H - 70), cena["rodape"], font=fonte(18), fill=COR["texto2"])

    elif tp == "onda":
        prog = min(1.0, t / 0.55)
        tela = tela_onda(NERVOS["estudos"][cena["eid"]], prog, t > 0.6)
        im.paste(tela, (50, 110))
        d.rectangle([50, 110, 50 + tela.width, 110 + tela.height], outline=COR["onda"], width=3)
        xt, larg = 790, W - 790 - 40
        y = texto_bloco(d, (xt, 120), cena["titulo"], 44, COR["onda"], larg, True)
        y = texto_bloco(d, (xt, y + 20), cena["texto"], ajustar_tam(cena["texto"], larg, 230, 32, 20), COR["texto"], larg, True)
        texto_bloco(d, (xt, y + 24), cena["extra"], 24, COR["amarelo"], larg)
        d.text((50, 570), "Onda simulada pelo app, só para mostrar o formato.", font=fonte(20), fill=COR["texto2"])

    elif tp == "alerta":
        d.rounded_rectangle([60, 120, W - 60, H - 80], 26, fill=(120, 20, 20, 170), outline=COR["alerta"], width=6)
        d.text((120, 215), "!", font=fonte(110, True), fill=(255, 255, 255), anchor="lm")
        texto_bloco(d, (200, 150), cena["titulo"], 48, (255, 255, 255), W - 320, True)
        texto_bloco(d, (200, 230), cena["texto"], ajustar_tam(cena["texto"], W - 320, 330, 38, 22), (255, 235, 235), W - 320)

    if t < 0.06:
        a = 1 - t / 0.06
        im = Image.blend(im, Image.new("RGB", (W, H), (0, 0, 0)), a * 0.85)
    return im


def gerar(eid, voz):
    e, cenas = roteiro_evocado(eid) if eid in EVOCADOS["estudos"] else roteiro(eid)
    for c in cenas:
        c["eid"] = eid
    audio = bytearray()
    duracoes = []
    for c in cenas:
        pcm = voz.falar(c["fala"])
        pausa = bytes(int(voz.taxa * 0.7) * 2)
        audio += bytes(int(voz.taxa * 0.25) * 2) + pcm + pausa
        duracoes.append(0.25 + len(pcm) / 2 / voz.taxa + 0.7)
    tmp_wav = os.path.join(PROD, eid + ".wav")
    with wave.open(tmp_wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(voz.taxa)
        w.writeframes(bytes(audio))
    saida = os.path.join(AQUI, eid + ".mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
           "-r", str(FPS), "-i", "-", "-i", tmp_wav, "-c:v", "libx264", "-preset", "medium", "-crf", "26",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-ar", "44100", "-shortest", "-movflags", "+faststart", saida]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for c, dur in zip(cenas, duracoes):
        n = max(1, int(round(dur * FPS)))
        for i in range(n):
            ff.stdin.write(render(c, i / n, e["nome"]).tobytes())
    ff.stdin.close()
    ff.wait()
    os.remove(tmp_wav)
    return saida, sum(duracoes), len(cenas)


def todos():
    ids = []
    for m in ("superior", "inferior"):
        ids += NERVOS["membros"][m]["ordem"]
    return ids + list(EVOCADOS["estudos"])


if __name__ == "__main__":
    alvo = sys.argv[1:] or todos()
    voz = Voz()
    for eid in alvo:
        s, dur, n = gerar(eid, voz)
        print("%s  %.0f s  %d cenas" % (s, dur, n), flush=True)
