"""Servidor local do Assistente Neuro+ (só biblioteca padrão do Python 3.10 ou mais novo).

Abre em http://127.0.0.1:8765 (porta muda com NEUROPLUS_PORTA).
Recebe traçados de três jeitos:
  1) POST /api/traco com JSON (o Neuro+ ou o live-runtime manda as amostras);
  2) pasta vigiada (NEUROPLUS_PASTA_TRACOS, padrão ./tracos_entrada): arquivos .json, .csv ou .txt exportados;
  3) simulador (POST /api/simular), para treinar sem paciente.
"""
import base64
import json
import os
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

from motor.base import base, PASTA_BASE  # noqa: E402
from motor.deteccao import analisar, Sessao  # noqa: E402
from chat import assistente  # noqa: E402
from testes import simulador  # noqa: E402

PORTA = int(os.environ.get("NEUROPLUS_PORTA", "8765"))
PASTA_WEB = os.path.join(AQUI, "web")
PASTA_TRACOS = os.environ.get("NEUROPLUS_PASTA_TRACOS", os.path.join(AQUI, "tracos_entrada"))
ARQ_CALIBRACAO = os.path.join(PASTA_BASE, "teclas_calibradas.json")
# vídeos por nervo (<estudo_id>.mp4): pasta do ambiente, ./videos ou ../videos
PASTAS_VIDEOS = [x for x in (os.environ.get("NEUROPLUS_PASTA_VIDEOS"), os.path.join(AQUI, "videos"),
                             os.path.join(os.path.dirname(AQUI), "videos")) if x]


def caminho_video(eid):
    if not eid or not all(c.isalnum() or c == "_" for c in eid):
        return None
    for pasta in PASTAS_VIDEOS:
        cam = os.path.join(pasta, eid + ".mp4")
        if os.path.isfile(cam):
            return cam
    return None

TIPOS = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
         ".ico": "image/x-icon", ".json": "application/json; charset=utf-8"}


class Estado:
    def __init__(self):
        self.trava = threading.Lock()
        self.sessao = Sessao()
        self.estudo_atual = None
        self.ponto_atual = None
        self.eventos = []  # [{n, traco_resumido, analise}]
        self.n = 0

    def publicar(self, traco, analise, origem):
        with self.trava:
            self.n += 1
            amostras = traco.get("amostras", [])
            passo = max(1, len(amostras) // 1500)  # a tela não precisa de mais que ~1500 pontos
            ev = {"n": self.n, "origem": origem, "hora": time.strftime("%H:%M:%S"),
                  "traco": {"amostras": amostras[::passo], "fs": float(traco.get("fs", 20000)) / passo,
                            "pre_ms": traco.get("pre_ms", 0), "estudo_id": traco.get("estudo_id"),
                            "ponto": traco.get("ponto"), "intensidade_mA": traco.get("intensidade_mA"),
                            "sensibilidade": traco.get("sensibilidade"), "varredura": traco.get("varredura")},
                  "analise": analise}
            self.eventos.append(ev)
            self.eventos = self.eventos[-50:]
            return ev


ESTADO = Estado()


# ---------------------------------------------------------------- calibração de teclas
def ler_calibracao():
    try:
        with open(ARQ_CALIBRACAO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def aplicar_calibracao():
    """Teclas confirmadas pelo usuário passam a valer como 'confirmada no aparelho'."""
    cal = ler_calibracao()
    teclas = base().aparelho["teclas"]
    for chave, c in cal.items():
        if chave in teclas:
            if c.get("funcao"):
                teclas[chave]["funcao"] = c["funcao"]
            teclas[chave]["confianca"] = "confirmada no aparelho" if c.get("confirmada") else teclas[chave]["confianca"]


def salvar_calibracao(chave, confirmada, funcao=None):
    cal = ler_calibracao()
    cal[chave] = {"confirmada": bool(confirmada), "funcao": funcao or "", "quando": time.strftime("%Y-%m-%d %H:%M")}
    with open(ARQ_CALIBRACAO, "w", encoding="utf-8") as f:
        json.dump(cal, f, ensure_ascii=False, indent=2)
    aplicar_calibracao()


# ---------------------------------------------------------------- entrada de traçados
def processar_traco(traco, origem="api"):
    if not traco.get("estudo_id") and ESTADO.estudo_atual:
        traco["estudo_id"] = ESTADO.estudo_atual
    if not traco.get("ponto") and ESTADO.ponto_atual:
        traco["ponto"] = ESTADO.ponto_atual
    if not traco.get("amostras"):
        raise ValueError("traço sem amostras")
    analise = analisar(traco, ESTADO.sessao)
    return ESTADO.publicar(traco, analise, origem)


def ler_arquivo_traco(caminho):
    ext = os.path.splitext(caminho)[1].lower()
    with open(caminho, encoding="utf-8", errors="replace") as f:
        txt = f.read()
    if ext == ".json":
        return json.loads(txt)
    # CSV ou TXT: uma coluna (µV) ou duas (ms; µV). Linhas com '#' podem trazer chave=valor.
    meta, tempos, valores = {}, [], []
    for linha in txt.splitlines():
        linha = linha.strip()
        if not linha:
            continue
        if linha.startswith("#"):
            if "=" in linha:
                k, v = linha[1:].split("=", 1)
                meta[k.strip()] = v.strip()
            continue
        partes = [p for p in linha.replace(";", ",").replace("\t", ",").split(",") if p.strip()]
        try:
            nums = [float(p.replace(" ", "")) for p in partes]
        except ValueError:
            continue  # cabeçalho
        if len(nums) == 1:
            valores.append(nums[0])
        elif len(nums) >= 2:
            tempos.append(nums[0])
            valores.append(nums[1])
    traco = {"amostras": valores}
    if len(tempos) >= 2:
        dt = (tempos[-1] - tempos[0]) / (len(tempos) - 1)
        if dt > 0:
            traco["fs"] = 1000.0 / dt
            traco["pre_ms"] = max(0.0, -tempos[0])
    for k, v in meta.items():
        try:
            traco[k] = float(v) if k in ("fs", "pre_ms", "intensidade_mA", "duracao_ms", "temperatura_C",
                                         "distancia_cm", "limite_uV") else v
        except ValueError:
            traco[k] = v
    return traco


def vigiar_pasta():
    os.makedirs(PASTA_TRACOS, exist_ok=True)
    vistos = {}
    for nome in os.listdir(PASTA_TRACOS):
        vistos[nome] = os.path.getmtime(os.path.join(PASTA_TRACOS, nome))
    while True:
        time.sleep(1.0)
        try:
            for nome in sorted(os.listdir(PASTA_TRACOS)):
                if not nome.lower().endswith((".json", ".csv", ".txt")):
                    continue
                cam = os.path.join(PASTA_TRACOS, nome)
                mt = os.path.getmtime(cam)
                if vistos.get(nome) == mt:
                    continue
                if time.time() - mt < 0.5:  # ainda sendo gravado
                    continue
                vistos[nome] = mt
                try:
                    processar_traco(ler_arquivo_traco(cam), origem="pasta: " + nome)
                except Exception as e:  # um arquivo ruim não derruba o vigia
                    ESTADO.publicar({"amostras": []}, {"veredito": "ERRO", "resumo": "Não consegui ler %s: %s" % (nome, e),
                                                       "alertas": [], "achados": [], "medidas": {}}, "pasta")
        except OSError:
            pass


# ---------------------------------------------------------------- simulador
DEFEITOS = {
    "boa": "Onda boa",
    "nao_supramaximo": "Choque fraco (não supramáximo)",
    "ruido_60hz": "Chiado de 60 Hz (terra ruim)",
    "linha_torta": "Linha de base torta",
    "positiva_inicial": "G1 fora do ponto motor",
    "artefato": "Artefato do choque",
    "saturada": "Onda cortada",
    "onda_grande": "Onda grande na tela",
    "pequena_doente": "Onda pequena e lenta (doença)",
    "ausente": "Sem resposta",
}


def simular(estudo_id, defeito):
    from motor.deteccao import _parse_escala
    e = base().estudo(estudo_id) or {}
    tipo = "sensitivo" if e.get("tipo") == "sensitivo" else "motor"
    cfg = e.get("config", {})
    sens_txt = cfg.get("sensibilidade") if isinstance(cfg.get("sensibilidade"), str) else None
    sens = _parse_escala(sens_txt, 2000 if tipo == "motor" else 20)
    amp = 3.0 * sens  # onda boa ocupa 3 quadradinhos
    lat = 3.5 if tipo == "motor" else 3.0
    ruido = 20.0 if tipo == "motor" else 0.6
    kw = {"amp_uV": amp, "lat_ms": lat, "ruido_uV": ruido, "semente": int(time.time() * 1000) % 100000}
    if defeito == "ruido_60hz":
        kw["hz60_uV"] = 300 if tipo == "motor" else 4
    elif defeito == "linha_torta":
        kw["inclinacao_uV_ms"] = (0.06 if tipo == "motor" else 0.15) * amp
    elif defeito == "positiva_inicial":
        kw["positiva_inicial"] = 0.35
    elif defeito == "artefato":
        kw.update(artefato_uV=0.8 * amp, artefato_tau_ms=1.2)
    elif defeito == "saturada":
        kw["limite_uV"] = 0.6 * amp
    elif defeito == "onda_grande":
        kw["amp_uV"] = 6.0 * sens
    elif defeito == "pequena_doente":
        kw.update(amp_uV=0.3 * amp, lat_ms=lat * 1.8)
    elif defeito == "ausente":
        kw["amp_uV"] = 0.0
    ponto = ESTADO.ponto_atual or ((e.get("estimulos") or [{}])[0].get("id"))
    extra = {"estudo_id": estudo_id, "tipo": e.get("tipo", tipo), "sensibilidade": sens_txt,
             "varredura": cfg.get("varredura") if isinstance(cfg.get("varredura"), str) else None,
             "temperatura_C": 33 if e.get("membro") == "superior" else 32, "ponto": ponto}
    # choque anterior mais fraco, só para o histórico (mostra se o choque já é supramáximo)
    ESTADO.sessao._h.pop((estudo_id, ponto), None)
    antes = dict(kw, semente=kw["semente"] + 1)
    if defeito == "nao_supramaximo":
        antes["amp_uV"] = kw["amp_uV"] * 0.7
    if kw["amp_uV"] > 0:
        t0 = simulador.gerar(tipo, **antes)
        t0.update(extra, intensidade_mA=24)
        analisar(t0, ESTADO.sessao)
    t = simulador.gerar(tipo, **kw)
    t.update(extra, intensidade_mA=30)
    return processar_traco(t, origem="simulador: " + DEFEITOS.get(defeito, defeito))


# ---------------------------------------------------------------- HTTP
class Manipulador(BaseHTTPRequestHandler):
    server_version = "AssistenteNeuroPlus/1.0"

    def log_message(self, fmt, *args):  # silencioso
        pass

    def _json(self, obj, codigo=200):
        dados = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(dados)

    def _corpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 30 * 1024 * 1024:
            raise ValueError("corpo grande demais")
        bruto = self.rfile.read(n) if n else b"{}"
        return json.loads(bruto.decode("utf-8") or "{}")

    def _arquivo(self, rel):
        rel = rel.lstrip("/") or "index.html"
        cam = os.path.normpath(os.path.join(PASTA_WEB, rel))
        if not cam.startswith(PASTA_WEB) or not os.path.isfile(cam):
            self.send_error(404)
            return
        with open(cam, "rb") as f:
            dados = f.read()
        self.send_response(200)
        self.send_header("Content-Type", TIPOS.get(os.path.splitext(cam)[1], "application/octet-stream"))
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(dados)

    def _video(self, cam):
        """Serve o mp4 com suporte a Range, para o vídeo poder avançar e voltar."""
        if not cam:
            self.send_error(404)
            return
        total = os.path.getsize(cam)
        ini, fim, codigo = 0, total - 1, 200
        faixa = self.headers.get("Range", "")
        if faixa.startswith("bytes="):
            a, _, z = faixa[6:].split(",")[0].partition("-")
            try:
                if a:
                    ini = int(a)
                    fim = min(int(z), total - 1) if z else total - 1
                else:
                    ini = max(0, total - int(z))
                codigo = 206
            except ValueError:
                ini, fim, codigo = 0, total - 1, 200
            if ini > fim or ini >= total:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % total)
                self.end_headers()
                return
        self.send_response(codigo)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(fim - ini + 1))
        if codigo == 206:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (ini, fim, total))
        self.end_headers()
        try:
            with open(cam, "rb") as f:
                f.seek(ini)
                falta = fim - ini + 1
                while falta > 0:
                    bloco = f.read(min(65536, falta))
                    if not bloco:
                        break
                    self.wfile.write(bloco)
                    falta -= len(bloco)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # ------------------------------ GET
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        p = u.path
        b = base()
        try:
            if p == "/api/estado":
                return self._json({
                    "ia": bool(assistente._chave()), "modelo": assistente.MODELO,
                    "outras_ias": [n for n, k in (("ChatGPT", "OPENAI_API_KEY"), ("Gemini", "GEMINI_API_KEY"),
                                                  ("Grok", "XAI_API_KEY")) if os.environ.get(k)],
                    "estudo_atual": ESTADO.estudo_atual, "ponto_atual": ESTADO.ponto_atual,
                    "pasta_tracos": PASTA_TRACOS, "ultimo": ESTADO.n})
            if p == "/api/membros":
                membros = []
                for mid, m in b.nervos["membros"].items():
                    membros.append({"id": mid, "nome": m["nome"], "posicao_paciente": m.get("posicao_paciente", ""),
                                    "temperatura": m.get("temperatura"),
                                    "estudos": [{"id": eid, "nome": b.nervos["estudos"][eid]["nome"],
                                                 "tipo": b.nervos["estudos"][eid]["tipo"]} for eid in m["ordem"]]})
                membros.append({"id": "evocados", "nome": "Potenciais evocados",
                                "posicao_paciente": b.evocados.get("preparo_pele", ""),
                                "medida_10_20": b.evocados.get("medida_10_20", ""),
                                "estudos": [{"id": eid, "nome": e["nome"], "tipo": "evocado"}
                                            for eid, e in b.evocados["estudos"].items()]})
                return self._json({"membros": membros, "padroes": b.nervos.get("padroes_gerais", {})})
            if p.startswith("/api/estudo/"):
                eid = urllib.parse.unquote(p.rsplit("/", 1)[1])
                e = b.estudo(eid)
                if not e:
                    return self._json({"erro": "estudo não encontrado"}, 404)
                texto = json.dumps(e, ensure_ascii=False)
                video = "/videos/%s.mp4" % eid if caminho_video(eid) else None
                return self._json({"estudo": e, "termos": b.termos_no_texto(texto), "video": video})
            if p.startswith("/videos/") and p.endswith(".mp4"):
                return self._video(caminho_video(urllib.parse.unquote(p[8:-4])))
            if p == "/api/aparelho":
                return self._json(b.aparelho)
            if p == "/api/glossario":
                return self._json(b.glossario)
            if p == "/api/eventos":
                desde = int((q.get("desde") or ["0"])[0])
                with ESTADO.trava:
                    evs = [e for e in ESTADO.eventos if e["n"] > desde]
                return self._json({"eventos": evs, "ultimo": ESTADO.n})
            if p == "/api/defeitos":
                return self._json({"defeitos": [{"id": k, "nome": v} for k, v in DEFEITOS.items()]})
            if p.startswith("/api/"):
                return self._json({"erro": "rota desconhecida"}, 404)
            return self._arquivo(p)
        except Exception as e:
            return self._json({"erro": str(e)}, 500)

    # ------------------------------ POST
    def do_POST(self):
        p = urllib.parse.urlparse(self.path).path
        try:
            c = self._corpo()
            if p == "/api/traco":
                ev = processar_traco(c, origem=c.get("origem", "api"))
                return self._json(ev)
            if p == "/api/simular":
                return self._json(simular(c.get("estudo_id") or ESTADO.estudo_atual or "mediano_motor",
                                          c.get("defeito", "boa")))
            if p == "/api/estudo_atual":
                ESTADO.estudo_atual = c.get("estudo_id")
                ESTADO.ponto_atual = c.get("ponto")
                return self._json({"ok": True})
            if p == "/api/chat":
                r = assistente.responder(c.get("pergunta", ""), c.get("historico"),
                                         c.get("estudo_id") or ESTADO.estudo_atual,
                                         ESTADO.eventos[-1]["analise"] if ESTADO.eventos else None,
                                         bool(c.get("outras_ias")))
                return self._json(r)
            if p == "/api/camera":
                img = c.get("imagem", "")
                mime = "image/jpeg"
                if img.startswith("data:"):
                    cab, img = img.split(",", 1)
                    mime = cab[5:].split(";")[0] or mime
                base64.b64decode(img[:100] + "==", validate=False)
                return self._json(assistente.conferir_foto(img, mime, c.get("estudo_id") or ESTADO.estudo_atual))
            if p == "/api/sessao/limpar":
                ESTADO.sessao.limpar()
                return self._json({"ok": True})
            if p == "/api/teclas/calibrar":
                salvar_calibracao(c["chave"], c.get("confirmada"), c.get("funcao"))
                return self._json({"ok": True, "tecla": base().tecla(c["chave"])})
            return self._json({"erro": "rota desconhecida"}, 404)
        except Exception as e:
            return self._json({"erro": str(e)}, 400)


def iniciar(porta=PORTA, em_thread=False):
    """Sobe o servidor. Com em_thread=True volta na hora (para o Neuro+ chamar de dentro dele)."""
    aplicar_calibracao()
    threading.Thread(target=vigiar_pasta, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", porta), Manipulador)
    if em_thread:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv
    print("Assistente Neuro+ em http://127.0.0.1:%d (Ctrl+C para sair)" % porta)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return srv


if __name__ == "__main__":
    iniciar()
