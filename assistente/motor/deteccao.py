"""Motor de detecção de erros de sinal para o Neuro-MEP-Micro.

Só usa a biblioteca padrão do Python (roda no notebook sem instalar nada).

Convenção do traçado (igual ao Neuro-MEP.NET):
  amostras em microvolts (µV), G1 menos G2.
  Onda negativa = deflexão para cima na tela.
  t = 0 é o momento do choque; 'pre_ms' diz quantos ms existem antes do choque.

A função principal é analisar(traco, sessao). Ela devolve:
  medidas (latência, amplitude, ruído...), alertas (vermelho/amarelo/verde)
  e um veredito: REFAZER, INVESTIGAR ou PODE GUARDAR.
O motor nunca bloqueia o exame: só avisa e explica.
"""
import math

from .base import base

NIVEL_ORDEM = {"vermelho": 0, "amarelo": 1, "verde": 2, "info": 3}


# ---------------------------------------------------------------- utilidades
def _media(v):
    return sum(v) / len(v) if v else 0.0


def _rms(v):
    if not v:
        return 0.0
    m = _media(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))


def _ajuste_linear(v, dt):
    n = len(v)
    if n < 3:
        return 0.0, _media(v)
    xs = [i * dt for i in range(n)]
    mx, my = _media(xs), _media(v)
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return 0.0, my
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, v))
    a = sxy / sxx
    return a, my - a * mx


def _amplitude_freq(v, fs, f):
    """Amplitude (pico) da componente de frequência f (Goertzel/DFT simples)."""
    n = len(v)
    if n < 4:
        return 0.0
    m = _media(v)
    re_, im_ = 0.0, 0.0
    w = 2 * math.pi * f / fs
    for i, x in enumerate(v):
        re_ += (x - m) * math.cos(w * i)
        im_ -= (x - m) * math.sin(w * i)
    return 2 * math.sqrt(re_ * re_ + im_ * im_) / n


def _resolver(A, y):
    """Resolve sistema linear pequeno (eliminação de Gauss)."""
    n = len(y)
    M = [row[:] + [y[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            return None
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    return [M[i][n] / M[i][i] for i in range(n)]


def _senoide(v, fs, f, mascara=None):
    """Amplitude de uma senoide de f Hz ajustada por mínimos quadrados (com tendência linear),
    usando só as amostras fora da resposta. Funciona mesmo com buracos no traço."""
    idx = [i for i in range(len(v)) if mascara is None or mascara[i]]
    if len(idx) < 8:
        return None
    w = 2 * math.pi * f / fs
    cols = lambda i: (1.0, i / fs, math.sin(w * i), math.cos(w * i))
    A = [[0.0] * 4 for _ in range(4)]
    y = [0.0] * 4
    for i in idx:
        c = cols(i)
        for a in range(4):
            y[a] += c[a] * v[i]
            for b_ in range(4):
                A[a][b_] += c[a] * c[b_]
    sol = _resolver(A, y)
    if sol is None:
        return None
    return math.hypot(sol[2], sol[3])


def _parse_escala(txt, padrao):
    """'2 mV/div' -> 2000 (µV); '5 ms/div' -> 5.0; aceita número puro."""
    if txt is None:
        return padrao
    if isinstance(txt, (int, float)):
        return float(txt)
    s = str(txt).replace(",", ".").lower()
    num = ""
    for ch in s:
        if ch.isdigit() or ch == ".":
            num += ch
        elif num:
            break
    if not num:
        return padrao
    val = float(num)
    if "mv" in s:
        val *= 1000.0
    return val


def _cria_alerta(erro_id, extra=None, estudo=None, detalhe=None):
    b = base()
    e = b.erros[erro_id]
    correcao = e["correcao"]
    if extra:
        correcao = correcao + " " + extra
    if estudo and erro_id in ("ruido_60hz", "linha_base_inclinada", "terra_fora_do_meio", "artefato_estimulo"):
        terra = (estudo.get("eletrodos") or {}).get("terra")
        if isinstance(terra, dict) and terra.get("leigo"):
            correcao += " Neste exame ({}), o terra vai: {} ({}).".format(
                estudo.get("nome", ""), terra["leigo"], terra.get("anatomico", terra.get("pos", "")))
        elif isinstance(estudo.get("terra"), str):
            correcao += " Neste exame o terra vai: " + estudo["terra"]
    teclas = [t for t in (b.tecla(k) for k in e.get("teclas", [])) if t]
    return {
        "id": erro_id,
        "nivel": e["nivel"],
        "alerta": e["alerta"],
        "sinal": e["sinal"],
        "correcao": correcao,
        "detalhe": detalhe or "",
        "teclas": teclas,
        "termos": b.termos_no_texto(e["alerta"] + " " + correcao),
    }


# ---------------------------------------------------------------- análise de um traçado de condução
def medir(traco):
    """Mede latência, amplitude, ruído, artefato e forma da onda de um traçado."""
    v = [float(x) for x in traco["amostras"]]
    fs = float(traco.get("fs", 20000))
    dt_ms = 1000.0 / fs
    pre_ms = float(traco.get("pre_ms", 0.0))
    i0 = int(round(pre_ms / dt_ms))  # índice do choque
    tipo = traco.get("tipo", "motor")
    n = len(v)
    dur_total_ms = n * dt_ms - pre_ms

    # linha de base: antes do choque se houver, senão o último quinto do traço
    if i0 >= int(2 / dt_ms):
        base_seg = v[: max(1, i0 - int(0.2 / dt_ms))]
        base_origem = "pre"
    else:
        base_seg = v[int(n * 0.8):]
        base_origem = "fim"
    linha_base = _media(base_seg)
    ruido_rms = _rms(base_seg)
    ruido_pp = (max(base_seg) - min(base_seg)) if base_seg else 0.0

    # artefato de estímulo: do choque até o sinal voltar perto da linha de base
    lim_art = max(3 * ruido_rms, 0.02 * (max(v) - min(v)), 1.0)
    janela_art = v[i0: min(n, i0 + int(3.0 / dt_ms))]
    art_amp = max((abs(x - linha_base) for x in janela_art), default=0.0)
    j = i0
    fim_art = i0
    # o artefato tem que acabar: procura primeiro ponto (até 3 ms) onde fica 0,3 ms seguidos perto da base
    seguidos = int(0.3 / dt_ms) or 1
    k = 0
    while j < min(n, i0 + int(3.0 / dt_ms)):
        if abs(v[j] - linha_base) < lim_art:
            k += 1
            if k >= seguidos:
                fim_art = j - seguidos + 1
                break
        else:
            k = 0
        j += 1
    else:
        fim_art = j
    fim_art_ms = (fim_art - i0) * dt_ms

    # procura o pico negativo principal depois do artefato
    inicio_busca = max(fim_art, i0 + int(0.5 / dt_ms))
    resp = v[inicio_busca:]
    if not resp:
        return {"ok": False, "motivo": "traço curto demais"}
    idx_neg = min(range(len(resp)), key=lambda i: resp[i]) + inicio_busca
    idx_pos_depois = (max(range(idx_neg - inicio_busca, len(resp)), key=lambda i: resp[i]) + inicio_busca
                      if idx_neg - inicio_busca < len(resp) else idx_neg)
    amp_neg = linha_base - v[idx_neg]  # µV, positivo = onda negativa grande
    amp_pp = v[idx_pos_depois] - v[idx_neg]

    # início (onset): volta do pico negativo até sair da linha de base
    lim_onset = max(2.5 * ruido_rms, 0.05 * abs(amp_neg))
    onset = idx_neg
    while onset > inicio_busca and (linha_base - v[onset - 1]) > lim_onset:
        onset -= 1

    # deflexão positiva antes do início (só faz sentido no motor)
    pre_onset = v[inicio_busca:onset] if onset > inicio_busca else []
    pos_ini = max((x - linha_base for x in pre_onset), default=0.0)

    # saturação: topo achatado
    vmax, vmin = max(v), min(v)
    clip = traco.get("limite_uV")
    def _plano(alvo):
        c, melhor = 0, 0
        for x in v:
            if abs(x - alvo) <= max(abs(alvo) * 0.001, 0.5):
                c += 1
                melhor = max(melhor, c)
            else:
                c = 0
        return melhor
    saturado = _plano(vmax) >= max(5, int(0.25 / dt_ms)) or _plano(vmin) >= max(5, int(0.25 / dt_ms))
    if clip:
        saturado = saturado or vmax >= clip * 0.995 or vmin <= -clip * 0.995

    # 60 Hz e 50 Hz: ajuste de senoide só nas amostras fora do artefato e da resposta
    mascara = [True] * n
    a_ = max(0, i0 - int(0.2 / dt_ms))
    # fim da resposta: depois do pico positivo, quando o sinal fica 1 ms perto da linha de base
    b_ = max(fim_art, idx_pos_depois)
    perto, preciso = 0, int(1.0 / dt_ms)
    lim_volta = max(3 * ruido_rms, 0.03 * abs(amp_neg))
    while b_ < n and perto < preciso:
        perto = perto + 1 if abs(v[b_] - linha_base) < lim_volta else 0
        b_ += 1
    for i in range(a_, b_):
        mascara[i] = False
    livres = sum(mascara) * dt_ms
    total_ms = n * dt_ms
    hz60 = _senoide(v, fs, 60.0, mascara) if total_ms >= 16 and livres >= 6 else None
    hz50 = _senoide(v, fs, 50.0, mascara) if total_ms >= 20 and livres >= 6 else None
    # inclinação: reta pelos trechos livres (fora do artefato e da onda), que pegam o traço inteiro
    idx_livres = [i for i in range(n) if mascara[i]]
    if len(idx_livres) * dt_ms >= 4:
        xs = [i * dt_ms for i in idx_livres]
        ys = [v[i] for i in idx_livres]
        mx, my = _media(xs), _media(ys)
        den = sum((x - mx) ** 2 for x in xs)
        inclinacao = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0
    else:
        inclinacao, _ = _ajuste_linear(v[int(n * 0.8):] if base_origem == "fim" else base_seg, dt_ms)

    return {
        "ok": True,
        "fs": fs,
        "duracao_ms": dur_total_ms,
        "linha_base_uV": linha_base,
        "ruido_rms_uV": ruido_rms,
        "ruido_pp_uV": ruido_pp,
        "artefato_amp_uV": art_amp,
        "artefato_fim_ms": fim_art_ms,
        "latencia_inicio_ms": (onset - i0) * dt_ms,
        "latencia_pico_ms": (idx_neg - i0) * dt_ms,
        "amplitude_neg_uV": amp_neg,
        "amplitude_pp_uV": amp_pp,
        "deflexao_positiva_inicial_uV": pos_ini,
        "saturado": saturado,
        "hz60_uV": hz60,
        "hz50_uV": hz50,
        "inclinacao_uV_por_ms": inclinacao,
        "fim_resposta_ms": (idx_pos_depois - i0) * dt_ms,
        "tipo": tipo,
    }


def _formatar(m, tipo):
    if not m.get("ok"):
        return {}
    if tipo == "motor" or tipo == "onda_f" or tipo == "reflexo_h":
        amp = round(m["amplitude_neg_uV"] / 1000.0, 2)
        unidade = "mV"
    else:
        amp = round(m["amplitude_pp_uV"], 1)
        unidade = "µV"
    return {
        "latencia_inicio_ms": round(m["latencia_inicio_ms"], 2),
        "latencia_pico_ms": round(m["latencia_pico_ms"], 2),
        "amplitude": amp,
        "unidade": unidade,
        "ruido_rms_uV": round(m["ruido_rms_uV"], 2),
    }


# ---------------------------------------------------------------- regras
def analisar(traco, sessao=None):
    """traco: dict com amostras, fs, pre_ms, estudo_id, ponto, tipo, intensidade_mA,
    duracao_ms, sensibilidade, varredura, temperatura_C, distancia_cm.
    sessao: objeto Sessao (histórico do exame) ou None."""
    b = base()
    estudo = b.estudo(traco.get("estudo_id", "")) or {}
    tipo = traco.get("tipo") or estudo.get("tipo") or "motor"
    if tipo == "agulha":
        return analisar_agulha(traco, estudo)
    if tipo == "evocado":
        return analisar_evocado(traco, estudo, sessao)
    traco = dict(traco, tipo=tipo)
    m = medir(traco)
    alertas = []
    if not m.get("ok"):
        return {"veredito": "REFAZER", "alertas": [], "medidas": {}, "erro": m.get("motivo")}

    sensitivo = tipo == "sensitivo"
    amp_resp = m["amplitude_pp_uV"] if sensitivo else m["amplitude_neg_uV"]
    cfg = estudo.get("config", {})
    sens_uV = _parse_escala(traco.get("sensibilidade", cfg.get("sensibilidade")), 2000 if not sensitivo else 20)
    varr_ms = _parse_escala(traco.get("varredura", cfg.get("varredura")), 2 if not sensitivo else 1)

    # --- presença de resposta
    limiar_presenca = max(3 * m["ruido_pp_uV"], 1.0 if sensitivo else 50.0)
    presente = amp_resp > limiar_presenca

    # --- temperatura
    t = traco.get("temperatura_C")
    if t is not None:
        membro = estudo.get("membro", "superior")
        tmin = b.nervos["padroes_gerais"]["temperatura_minima_C"].get(
            "membro_superior" if membro == "superior" else "membro_inferior", 32)
        if float(t) < tmin:
            alertas.append(_cria_alerta("temperatura_baixa", detalhe="Temperatura {:.1f} °C, mínimo {} °C.".format(float(t), tmin)))

    # --- 60 Hz
    ref = max(amp_resp, 1.0)
    for f, chave in ((60, "hz60_uV"), (50, "hz50_uV")):
        val = m.get(chave)
        if val is None:
            continue
        lim_abs = 1.5 if sensitivo else 60.0
        if val > lim_abs:
            alertas.append(_cria_alerta("ruido_60hz", estudo=estudo,
                                        detalhe="Componente de {} Hz com {:.1f} µV.".format(f, val)))
            break

    # --- inclinação (só se não for o próprio chiado de 60 Hz)
    if presente and not any(a["id"] == "ruido_60hz" for a in alertas) and abs(m["inclinacao_uV_por_ms"]) * min(m["duracao_ms"], 20) > max(0.3 * ref, 5 if sensitivo else 100, 4 * m["ruido_rms_uV"]):
        alertas.append(_cria_alerta("linha_base_inclinada", estudo=estudo,
                                    detalhe="Inclinação {:.2f} µV/ms.".format(m["inclinacao_uV_por_ms"])))

    # --- saturação e escala da tela (com a linha torta, a escala e a forma não dão para julgar ainda)
    inclinada = any(a["id"] == "linha_base_inclinada" for a in alertas)
    if m["saturado"]:
        alertas.append(_cria_alerta("saturacao"))
    elif presente and not inclinada:
        divs = amp_resp / sens_uV
        if divs > 4.5:
            alertas.append(_cria_alerta("onda_grande_na_tela", detalhe="A onda ocupa {:.1f} divisões; ideal 2 a 4.".format(divs)))
        elif divs < 1.0:
            alertas.append(_cria_alerta("onda_pequena_na_tela", detalhe="A onda ocupa {:.1f} divisão; ideal 2 a 4.".format(divs)))
    janela = varr_ms * 10
    if presente and not inclinada and (m["latencia_inicio_ms"] > 0.8 * janela or m["fim_resposta_ms"] > 0.95 * janela):
        alertas.append(_cria_alerta("onda_fora_da_janela",
                                    detalhe="Tela com {:.0f} ms; a onda vai até {:.1f} ms.".format(janela, m["fim_resposta_ms"])))

    # --- artefato de estímulo
    if presente and (m["artefato_fim_ms"] >= m["latencia_inicio_ms"] - 0.1 or
                     (m["artefato_amp_uV"] > 0.5 * amp_resp and m["artefato_fim_ms"] > 0.6 * m["latencia_inicio_ms"])):
        alertas.append(_cria_alerta("artefato_estimulo", estudo=estudo,
                                    detalhe="Artefato até {:.2f} ms, onda começa em {:.2f} ms.".format(
                                        m["artefato_fim_ms"], m["latencia_inicio_ms"])))

    # --- deflexão positiva inicial no motor
    if tipo == "motor" and presente and not inclinada and m["deflexao_positiva_inicial_uV"] > max(0.1 * amp_resp, 3 * m["ruido_rms_uV"]):
        alertas.append(_cria_alerta("deflexao_inicial_positiva",
                                    detalhe="Desce {:.0f} µV antes de subir.".format(m["deflexao_positiva_inicial_uV"])))

    # --- relação sinal/ruído no sensitivo
    if sensitivo and presente and amp_resp < 3 * max(m["ruido_pp_uV"], 0.1):
        alertas.append(_cria_alerta("snr_baixo_sensitivo",
                                    detalhe="Onda {:.1f} µV, ruído {:.1f} µV pico a pico.".format(amp_resp, m["ruido_pp_uV"])))

    # --- ausência
    if not presente:
        alertas.append(_cria_alerta("ausencia_resposta",
                                    detalhe="Maior deflexão {:.1f} µV, ruído {:.1f} µV pico a pico.".format(amp_resp, m["ruido_pp_uV"])))

    # --- terra fora do meio: ruído e artefato juntos
    ids = {a["id"] for a in alertas}
    if "artefato_estimulo" in ids and ("ruido_60hz" in ids or "linha_base_inclinada" in ids):
        alertas.append(_cria_alerta("terra_fora_do_meio", estudo=estudo))

    # --- histórico: supramáximo, reprodutibilidade, queda proximal
    ponto = traco.get("ponto", "")
    if sessao is not None and presente:
        hist = sessao.historico(traco.get("estudo_id"), ponto)
        inten = traco.get("intensidade_mA")
        if inten is not None and tipo in ("motor", "sensitivo"):
            anteriores = [h for h in hist if h.get("intensidade_mA") is not None and h["intensidade_mA"] < inten and h.get("amp")]
            if anteriores:
                ult = max(anteriores, key=lambda h: h["intensidade_mA"])
                ganho = (amp_resp - ult["amp"]) / max(ult["amp"], 1e-6)
                if ganho > 0.05:
                    alertas.append(_cria_alerta("nao_supramaximo",
                                                detalhe="De {:.0f} para {:.0f} mA a onda cresceu {:.0f}%.".format(
                                                    ult["intensidade_mA"], inten, ganho * 100)))
            else:
                alertas.append({
                    "id": "confirmar_supramaximo", "nivel": "amarelo",
                    "alerta": "Ainda não sei se o choque é supramáximo.",
                    "sinal": "Só existe um choque neste ponto.",
                    "correcao": "Aperte F3 para subir o choque 20 a 30% e dê mais um choque único (amarelo '.'). Se a onda não crescer, está supramáximo.",
                    "detalhe": "", "teclas": [b.tecla("F3"), b.tecla("UNICO")], "termos": b.termos_no_texto("supramáximo")})
        mesmos = [h for h in hist if h.get("intensidade_mA") == inten and h.get("amp")]
        if mesmos:
            u = mesmos[-1]
            dif_amp = abs(amp_resp - u["amp"]) / max(u["amp"], 1e-6)
            dif_lat = abs(m["latencia_inicio_ms"] - u["lat"])
            lim_lat = 0.1 if sensitivo else 0.2
            if dif_amp > 0.10 or dif_lat > lim_lat:
                alertas.append(_cria_alerta("ondas_nao_reproduzem",
                                            detalhe="Diferença {:.0f}% na amplitude e {:.2f} ms na latência.".format(dif_amp * 100, dif_lat)))
        # queda proximal em relação ao ponto distal
        if tipo == "motor":
            pontos = [p.get("id") for p in estudo.get("estimulos", [])]
            if ponto in pontos and pontos.index(ponto) > 0:
                dist = sessao.melhor(traco.get("estudo_id"), pontos[0])
                if dist:
                    queda = (dist["amp"] - amp_resp) / max(dist["amp"], 1e-6)
                    lim = 0.5
                    if traco.get("estudo_id") == "tibial_motor":
                        lim = 0.71
                    elif traco.get("estudo_id") == "fibular_motor":
                        lim = 0.32
                    if queda > lim:
                        alertas.append(_cria_alerta("queda_proximal",
                                                    detalhe="Caiu {:.0f}% do {} para o {} (limite {:.0f}%).".format(
                                                        queda * 100, pontos[0], ponto, lim * 100)))

    # --- latência fora do esperado (só aviso: pode ser doença)
    esperado = estudo.get("onda_esperada", {})
    faixa = esperado.get("latencia_ms")
    if presente and faixa and ponto in ("", None, (estudo.get("estimulos") or [{}])[0].get("id")):
        lat = m["latencia_inicio_ms"] if tipo != "onda_f" else m["latencia_inicio_ms"]
        if lat < faixa[0] * 0.6:
            alertas.append(_cria_alerta("latencia_fora_esperado",
                                        extra="Latência curta demais costuma ser distância menor que a padrão ou contaminação por outro nervo.",
                                        detalhe="Latência {:.2f} ms; esperado {} a {} ms.".format(lat, faixa[0], faixa[1])))
        elif lat > faixa[1] * 1.3:
            a = _cria_alerta("latencia_fora_esperado",
                             extra="Se a distância, a temperatura e a caneta (preto perto) estiverem certas, a latência longa é da doença: pode guardar.",
                             detalhe="Latência {:.2f} ms; esperado até {} ms.".format(lat, faixa[1]))
            a["nivel"] = "info"
            alertas.append(a)

    # --- comparação com normal (informativo; patologia com técnica ok = guardar)
    achados = _comparar_normal(estudo, tipo, m, amp_resp, ponto)

    alertas.sort(key=lambda a: NIVEL_ORDEM.get(a["nivel"], 9))
    niveis = {a["nivel"] for a in alertas}
    if "vermelho" in niveis:
        veredito = "REFAZER"
        resumo = "Técnica com problema. Corrija o primeiro alerta vermelho e choque de novo."
    elif "amarelo" in niveis:
        veredito = "INVESTIGAR"
        resumo = "Confira os avisos amarelos antes de guardar."
    else:
        veredito = "PODE GUARDAR"
        resumo = ("Técnica boa. A onda está alterada, mas é verdadeira: guarde (feia e verdadeira, guarda)."
                  if achados else "Técnica boa e onda dentro do normal. Pode guardar (OK).")
    medidas = _formatar(m, tipo)
    if sessao is not None and presente:
        sessao.registrar(traco.get("estudo_id"), ponto, traco.get("intensidade_mA"), amp_resp, m["latencia_inicio_ms"])
    return {"veredito": veredito, "resumo": resumo, "alertas": alertas, "medidas": medidas,
            "achados": achados, "estudo": estudo.get("nome", ""), "ponto": ponto}


def _comparar_normal(estudo, tipo, m, amp_resp, ponto):
    normal = estudo.get("normal", {})
    achados = []
    distal = ponto in ("", None, (estudo.get("estimulos") or [{}])[0].get("id"))
    if not normal or not distal:
        return achados
    if tipo == "motor":
        if "amplitude_min_mV" in normal and amp_resp / 1000 < normal["amplitude_min_mV"]:
            achados.append("Amplitude {:.1f} mV abaixo do mínimo {} mV.".format(amp_resp / 1000, normal["amplitude_min_mV"]))
        if "latencia_distal_max_ms" in normal and m["latencia_inicio_ms"] > normal["latencia_distal_max_ms"]:
            achados.append("Latência distal {:.2f} ms acima de {} ms.".format(m["latencia_inicio_ms"], normal["latencia_distal_max_ms"]))
    elif tipo == "sensitivo":
        if "amplitude_min_uV" in normal and amp_resp < normal["amplitude_min_uV"]:
            achados.append("Amplitude {:.1f} µV abaixo do mínimo {} µV.".format(amp_resp, normal["amplitude_min_uV"]))
        if "latencia_pico_max_ms" in normal and m["latencia_pico_ms"] > normal["latencia_pico_max_ms"]:
            achados.append("Latência de pico {:.2f} ms acima de {} ms.".format(m["latencia_pico_ms"], normal["latencia_pico_max_ms"]))
    return achados


# ---------------------------------------------------------------- agulha
def analisar_agulha(traco, estudo):
    b = base()
    v = [float(x) for x in traco["amostras"]]
    fs = float(traco.get("fs", 20000))
    dt_ms = 1000.0 / fs
    fase = traco.get("fase", "repouso")  # repouso | insercao | contracao
    alertas, achados = [], []
    ruido = _rms(v[: int(len(v) * 0.1)] or v)
    mediana = sorted(abs(x) for x in v)[len(v) // 2] if v else 0
    lim = max(4 * mediana * 1.4826, 15.0)
    # picos acima do limiar
    picos = []
    i, refr = 1, int(2 / dt_ms)
    while i < len(v) - 1:
        if abs(v[i]) > lim and abs(v[i]) >= abs(v[i - 1]) and abs(v[i]) >= abs(v[i + 1]):
            picos.append(i)
            i += refr
        else:
            i += 1
    total_ms = len(v) * dt_ms
    if fase == "insercao" and len(picos) == 0 and (max(v) - min(v)) < 50:
        alertas.append(_cria_alerta("agulha_sem_atividade_insercao"))
    if fase == "repouso" and picos:
        amps = [abs(v[p]) for p in picos]
        grandes = [a for a in amps if a > 300]
        if len(grandes) >= 3:
            alertas.append(_cria_alerta("agulha_contracao_no_repouso",
                                        detalhe="{} potenciais grandes (acima de 300 µV) no repouso.".format(len(grandes))))
        else:
            pequenos = [p for p in picos if abs(v[p]) <= 300]
            if len(pequenos) >= 3:
                ints = [(pequenos[k + 1] - pequenos[k]) * dt_ms for k in range(len(pequenos) - 1)]
                regular = _rms(ints) / max(_media(ints), 1e-6) < 0.3 if ints else False
                freq = 1000.0 * (len(pequenos) - 1) / max((pequenos[-1] - pequenos[0]) * dt_ms, 1e-6)
                if regular and 0.5 <= freq <= 20:
                    achados.append("Potenciais pequenos e regulares em repouso ({:.1f} Hz): parece fibrilação ou onda aguda positiva. Se o paciente está relaxado, é achado verdadeiro: guarde.".format(freq))
    if fase == "contracao" and picos:
        subidas = []
        for p in picos:
            ini = p
            sinal = 1 if v[p] > 0 else -1
            while ini > 0 and (v[ini - 1] * sinal) < (v[ini] * sinal) and (p - ini) * dt_ms < 3:
                ini -= 1
            subidas.append((p - ini) * dt_ms)
        if subidas:
            med = sorted(subidas)[len(subidas) // 2]
            if med > 0.5:
                alertas.append(_cria_alerta("agulha_pum_distante", detalhe="Tempo de subida mediano {:.2f} ms.".format(med)))
            achados.append("{} unidades motoras captadas em {:.0f} ms.".format(len(picos), total_ms))
    alertas.sort(key=lambda a: NIVEL_ORDEM.get(a["nivel"], 9))
    niveis = {a["nivel"] for a in alertas}
    veredito = "REFAZER" if "vermelho" in niveis else "INVESTIGAR" if "amarelo" in niveis else "PODE GUARDAR"
    return {"veredito": veredito, "alertas": alertas, "achados": achados,
            "medidas": {"picos": len(picos), "ruido_rms_uV": round(ruido, 1)}, "estudo": estudo.get("nome", "")}


# ---------------------------------------------------------------- evocados
def _correlacao(a, b_):
    n = min(len(a), len(b_))
    if n < 3:
        return 0.0
    a, b_ = a[:n], b_[:n]
    ma, mb = _media(a), _media(b_)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b_))
    da = math.sqrt(sum((x - ma) ** 2 for x in a))
    db = math.sqrt(sum((y - mb) ** 2 for y in b_))
    return num / (da * db) if da and db else 0.0


def analisar_evocado(traco, estudo, sessao):
    alertas, achados = [], []
    imp = traco.get("impedancias_kohm")
    if imp:
        vals = list(imp.values()) if isinstance(imp, dict) else list(imp)
        if max(vals) > 5 or (max(vals) - min(vals)) > 1:
            alertas.append(_cria_alerta("impedancia_alta_evocado", detalhe="Impedâncias: {}.".format(imp)))
    rep = traco.get("replica")
    v = [float(x) for x in traco["amostras"]]
    fs = float(traco.get("fs", 5000))
    dt_ms = 1000.0 / fs
    if rep:
        r = _correlacao(v, [float(x) for x in rep])
        iv = max(range(len(v)), key=lambda i: abs(v[i]))
        ir = max(range(len(rep)), key=lambda i: abs(rep[i]))
        dif_lat = abs(iv - ir) * dt_ms
        janela = len(v) * dt_ms
        av, ar = max(abs(x) for x in v), max(abs(float(x)) for x in rep)
        dif_amp = abs(av - ar) / max(av, ar, 1e-6)
        if r < 0.8 or dif_lat > max(0.5, 0.01 * janela) or dif_amp > 0.2:
            alertas.append(_cria_alerta("replicas_diferentes_evocado",
                                        detalhe="Correlação {:.2f}, diferença de {:.2f} ms e {:.0f}% na amplitude.".format(r, dif_lat, dif_amp * 100)))
        else:
            achados.append("Réplicas reproduzem (correlação {:.2f}).".format(r))
    rr = traco.get("ruido_residual_uV")
    if rr is not None and traco.get("estudo_id") == "peate" and float(rr) > 0.2:
        alertas.append(_cria_alerta("ruido_residual_peate", detalhe="Ruído residual {:.2f} µV.".format(float(rr))))
    hz = _amplitude_freq(v, fs, 60.0) if len(v) * dt_ms >= 16 else None
    if hz is not None and hz > 0.3 * max(max(abs(x) for x in v), 1e-6):
        alertas.append(_cria_alerta("ruido_60hz", estudo=estudo, detalhe="60 Hz com {:.2f} µV.".format(hz)))
    alertas.sort(key=lambda a: NIVEL_ORDEM.get(a["nivel"], 9))
    niveis = {a["nivel"] for a in alertas}
    veredito = "REFAZER" if "vermelho" in niveis else "INVESTIGAR" if "amarelo" in niveis else "PODE GUARDAR"
    return {"veredito": veredito, "alertas": alertas, "achados": achados, "medidas": {}, "estudo": estudo.get("nome", "")}


# ---------------------------------------------------------------- sessão
class Sessao:
    """Guarda o histórico do exame para comparar choques e pontos."""

    def __init__(self):
        self._h = {}

    def historico(self, estudo_id, ponto):
        return list(self._h.get((estudo_id, ponto), []))

    def registrar(self, estudo_id, ponto, intensidade, amp, lat):
        self._h.setdefault((estudo_id, ponto), []).append(
            {"intensidade_mA": intensidade, "amp": amp, "lat": lat})

    def melhor(self, estudo_id, ponto):
        h = self._h.get((estudo_id, ponto), [])
        return max(h, key=lambda x: x["amp"]) if h else None

    def limpar(self):
        self._h.clear()
