"""Chat do assistente: o "neurofisiologista que conhece o Neuro-MEP-Micro de cabo a rabo".

Ordem de tentativa:
1) API da Claude (chave na variável de ambiente ANTHROPIC_API_KEY; nunca em arquivo).
   Usa o SDK oficial `anthropic` se estiver instalado; senão faz a mesma chamada só com urllib.
2) Sem chave ou sem internet: resposta offline montada a partir da base (glossário, erros, estudos).

Segunda opinião opcional (só quando o usuário liga a chave na tela): OpenAI (OPENAI_API_KEY),
Gemini (GEMINI_API_KEY) e Grok (XAI_API_KEY). Vai só a pergunta e o contexto técnico, nunca dado de paciente.
"""
import json
import os
import re
import unicodedata
import urllib.error
import urllib.request

from motor.base import base

MODELO = os.environ.get("NEUROPLUS_MODELO", "claude-opus-5-5")
ESFORCO = os.environ.get("NEUROPLUS_ESFORCO", "medium")
API_URL = "https://api.anthropic.com/v1/messages"
API_VERSAO = "2026-10-21"
BETA_FALLBACK = "server-side-fallback-2026-07-01"

SISTEMA = """Você é o neurofisiologista mais experiente do mundo em eletroneuromiografia (ENMG) e potenciais evocados, e conhece o aparelho Neurosoft Neuro-MEP-Micro de cabo a rabo: cada tecla do painel, cada botão giratório, cada tela do programa Neuro-MEP.NET.

Quem fala com você está fazendo o exame agora, com o paciente na maca. Pode ser alguém leigo. Regras:
- Responda em português do Brasil, curto, direto, como numa conversa de WhatsApp.
- Todo nome anatômico vem seguido de uma explicação simples entre parênteses e de como achar o ponto com a fita métrica a partir de um ponto fixo do corpo.
- Quando mandar mexer no aparelho, diga a tecla exata (F2, F3, Z, Σ, o amarelo ".", o botão giratório de cima, do meio ou de baixo) e o valor exato (por exemplo 2 mV/div, 5 ms/div, 0,2 ms).
- Diga se a onda deve ser guardada ou refeita. Onda feia por doença se guarda; onda feia por técnica se refaz.
- Nunca use travessão.
- A agulha é ato médico: só oriente a agulha para o médico.
- Se não tiver certeza, diga que não tem e o que conferir.
- Use os dados do aparelho e do estudo atual que vêm abaixo. Se uma tecla estiver marcada como "inferida", avise que vale conferir no aparelho.
"""


def _sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


# ---------------------------------------------------------------- contexto
def _contexto(estudo_id=None, ultima_analise=None):
    b = base()
    partes = []
    teclas = {k: {"onde": v["posicao"], "faz": v["funcao"], "confianca": v["confianca"]}
              for k, v in b.aparelho["teclas"].items()}
    partes.append("TECLAS DO NEURO-MEP-MICRO: " + json.dumps(teclas, ensure_ascii=False))
    partes.append("BOTÕES GIRATÓRIOS: " + json.dumps(b.aparelho["botoes_giratorios"], ensure_ascii=False))
    if estudo_id:
        e = b.estudo(estudo_id)
        if e:
            partes.append("ESTUDO ATUAL (" + estudo_id + "): " + json.dumps(e, ensure_ascii=False))
    if ultima_analise:
        partes.append("ÚLTIMA ONDA ANALISADA: " + json.dumps(ultima_analise, ensure_ascii=False)[:6000])
    return "\n\n".join(partes)


# ---------------------------------------------------------------- Claude
def _chave():
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def _corpo(sistema, mensagens, max_tokens):
    return {
        "model": MODELO,
        "max_tokens": max_tokens,
        "system": sistema,
        "messages": mensagens,
        "output_config": {"effort": ESFORCO},
        "fallbacks": "default",
    }


def _texto_da_resposta(resp):
    if resp.get("stop_reason") == "refusal":
        return None
    return "".join(bl.get("text", "") for bl in resp.get("content", []) if bl.get("type") == "text").strip()


def _chamar_claude(sistema, mensagens, max_tokens=4000):
    """Devolve o texto da resposta ou levanta RuntimeError."""
    chave = _chave()
    if not chave:
        raise RuntimeError("sem_chave")
    corpo = _corpo(sistema, mensagens, max_tokens)
    try:
        import anthropic  # SDK oficial, se o usuário tiver instalado
        cli = anthropic.Anthropic(api_key=chave)
        r = cli.beta.messages.create(betas=[BETA_FALLBACK], **corpo)
        resp = r.model_dump() if hasattr(r, "model_dump") else json.loads(r.json())
    except ImportError:
        req = urllib.request.Request(
            API_URL, data=json.dumps(corpo).encode("utf-8"), method="POST",
            headers={"x-api-key": chave, "anthropic-version": API_VERSAO,
                     "anthropic-beta": BETA_FALLBACK, "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as f:
                resp = json.loads(f.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detalhe = e.read().decode("utf-8", "replace")[:300]
            raise RuntimeError("http_%s: %s" % (e.code, detalhe))
        except urllib.error.URLError as e:
            raise RuntimeError("rede: %s" % e.reason)
    except Exception as e:  # erros do SDK
        raise RuntimeError(str(e)[:300])
    txt = _texto_da_resposta(resp)
    if txt is None:
        raise RuntimeError("recusa")
    return txt


# ---------------------------------------------------------------- offline
def resposta_offline(pergunta, estudo_id=None):
    b = base()
    q = _sem_acento(pergunta)
    palavras = [p for p in re.findall(r"[a-z0-9]{3,}", q)]
    linhas = []

    # 1) estudo atual: eletrodos e teclas
    if estudo_id:
        e = b.estudo(estudo_id)
        if e and any(p in q for p in ("terra", "g1", "g2", "eletrodo", "onde", "coloc", "cola")):
            el = dict(e.get("eletrodos", {}))
            if not el and isinstance(e.get("terra"), str):
                el = {"terra": {"leigo": e["terra"]}}
            alvo = [k for k in el if k.lower() in q]
            ordem = alvo + [k for k in el if k not in alvo] if alvo else list(el)
            for k in ordem:
                v = el[k]
                if isinstance(v, dict):
                    partes = [str(v.get("leigo", v.get("pos", ""))).rstrip(". "), str(v.get("medida", "")).rstrip(". ")]
                    linhas.append("🔌 %s: %s." % (k.upper(), ". ".join(x for x in partes if x)))
            for s_ in e.get("estimulos", [])[:2] if any(p in q for p in ("choque", "estim", "caneta")) else []:
                linhas.append("⚡ Choque (%s): %s. %s" % (s_["id"], s_.get("leigo", ""), s_.get("medida", "")))
        if e and any(p in q for p in ("tecla", "aperta", "config", "escala", "filtro", "sensib", "varred")):
            cfg = e.get("config", {})
            linhas.append("⚙️ Ajuste: " + ", ".join("%s %s" % (k, v) for k, v in cfg.items()))
            for passo in e.get("teclas_passo_a_passo", [])[:6]:
                linhas.append("• " + passo)

    # 2) erros que combinam
    pontos = []
    for eid, e in b.erros.items():
        alvo = _sem_acento(" ".join([eid.replace("_", " "), e["sinal"], e["alerta"], e["correcao"]]))
        s = sum(1 for p in palavras if p in alvo)
        if s:
            pontos.append((s, eid, e))
    pontos.sort(key=lambda x: -x[0])
    for s, eid, e in pontos[:1 if linhas else 2]:
        linhas.append("⚠️ " + e["alerta"] + "\nO que fazer: " + e["correcao"])

    # 3) termos do glossário
    for t in b.termos_no_texto(pergunta)[:3]:
        linhas.append("📍 " + t["termo"] + ": " + t["leigo"] + ". Como achar: " + t["achar"])

    if not linhas:
        return ("Estou sem a IA ligada agora (falta a chave ANTHROPIC_API_KEY ou a internet), então respondo pela base. "
                "Não achei nada direto para essa pergunta. Tente com palavras como: terra, ruído, chiado, onda pequena, "
                "positiva, supramáximo, temperatura, agulha, impedância, ou o nome do ponto (poplítea, maléolo, Erb).")
    return "(resposta da base, sem IA)\n\n" + "\n\n".join(linhas)


# ---------------------------------------------------------------- segunda opinião
def _post_json(url, corpo, cabecalhos, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(corpo).encode("utf-8"), method="POST",
                                 headers=dict({"content-type": "application/json"}, **cabecalhos))
    with urllib.request.urlopen(req, timeout=timeout) as f:
        return json.loads(f.read().decode("utf-8"))


def segunda_opiniao(pergunta, contexto):
    """Pergunta às outras IAs cujas chaves existirem. Devolve lista de {fonte, texto}."""
    prompt = SISTEMA + "\n\n" + contexto[:8000] + "\n\nPERGUNTA: " + pergunta
    out = []
    k = os.environ.get("OPENAI_API_KEY", "").strip()
    if k:
        try:
            r = _post_json("https://api.openai.com/v1/chat/completions",
                           {"model": os.environ.get("NEUROPLUS_MODELO_OPENAI", "gpt-4o"),
                            "messages": [{"role": "user", "content": prompt}]},
                           {"authorization": "Bearer " + k})
            out.append({"fonte": "ChatGPT", "texto": r["choices"][0]["message"]["content"]})
        except Exception as e:
            out.append({"fonte": "ChatGPT", "texto": "não respondeu (%s)" % str(e)[:120]})
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if k:
        try:
            modelo = os.environ.get("NEUROPLUS_MODELO_GEMINI", "gemini-2.5-pro")
            r = _post_json("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo,
                           {"contents": [{"parts": [{"text": prompt}]}]}, {"x-goog-api-key": k})
            out.append({"fonte": "Gemini", "texto": r["candidates"][0]["content"]["parts"][0]["text"]})
        except Exception as e:
            out.append({"fonte": "Gemini", "texto": "não respondeu (%s)" % str(e)[:120]})
    k = os.environ.get("XAI_API_KEY", "").strip()
    if k:
        try:
            r = _post_json("https://api.x.ai/v1/chat/completions",
                           {"model": os.environ.get("NEUROPLUS_MODELO_GROK", "grok-4"),
                            "messages": [{"role": "user", "content": prompt}]},
                           {"authorization": "Bearer " + k})
            out.append({"fonte": "Grok", "texto": r["choices"][0]["message"]["content"]})
        except Exception as e:
            out.append({"fonte": "Grok", "texto": "não respondeu (%s)" % str(e)[:120]})
    return out


# ---------------------------------------------------------------- API pública
def responder(pergunta, historico=None, estudo_id=None, ultima_analise=None, outras_ias=False):
    contexto = _contexto(estudo_id, ultima_analise)
    msgs = []
    for m in (historico or [])[-10:]:
        if m.get("papel") in ("user", "assistant") and m.get("texto"):
            msgs.append({"role": m["papel"], "content": m["texto"]})
    msgs.append({"role": "user", "content": pergunta})
    resultado = {"fonte": "claude", "texto": "", "outras": []}
    try:
        resultado["texto"] = _chamar_claude(SISTEMA + "\n\n" + contexto, msgs)
    except RuntimeError as e:
        resultado["fonte"] = "base"
        resultado["aviso"] = str(e)
        resultado["texto"] = resposta_offline(pergunta, estudo_id)
    if outras_ias:
        resultado["outras"] = segunda_opiniao(pergunta, contexto)
    resultado["termos"] = base().termos_no_texto(resultado["texto"])[:6]
    return resultado


def conferir_foto(imagem_b64, tipo_mime, estudo_id):
    """Fase 2: a câmera no tripé manda uma foto; a IA confere G1, G2, terra e a fita."""
    e = base().estudo(estudo_id) or {}
    pedido = ("Esta é uma foto de cima do membro do paciente durante o estudo '%s' no Neuro-MEP-Micro. "
              "Confira se o G1, o G2, o terra e a caneta de choque estão nos lugares certos e se a fita mostra a distância certa. "
              "Responda em até 6 linhas: primeiro 'CERTO' ou 'CORRIGIR', depois o que mudar, em linguagem simples, "
              "com quantos centímetros e para que lado. O que procurar: %s. Eletrodos esperados: %s. Estímulos: %s."
              % (e.get("nome", estudo_id), e.get("camera", ""), json.dumps(e.get("eletrodos", {}), ensure_ascii=False),
                 json.dumps(e.get("estimulos", e.get("estimulo", {})), ensure_ascii=False)))
    msgs = [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": tipo_mime, "data": imagem_b64}},
        {"type": "text", "text": pedido}]}]
    try:
        return {"fonte": "claude", "texto": _chamar_claude(SISTEMA, msgs, max_tokens=2000)}
    except RuntimeError as err:
        lista = [e.get("camera", "")] + ["%s: %s (%s)" % (k.upper(), v.get("leigo", ""), v.get("medida", ""))
                                         for k, v in e.get("eletrodos", {}).items() if isinstance(v, dict)]
        return {"fonte": "base", "aviso": str(err),
                "texto": "Sem a IA ligada não consigo olhar a foto. Confira você mesmo:\n• " + "\n• ".join(x for x in lista if x)}
