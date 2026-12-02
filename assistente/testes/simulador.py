"""Gera traçados simulados para testar o motor (sem aparelho)."""
import math
import random


def gerar(tipo="motor", fs=20000, dur_ms=20.0, pre_ms=2.0, lat_ms=3.5, amp_uV=8000.0, ruido_uV=None,
          hz60_uV=0.0, inclinacao_uV_ms=0.0, artefato_uV=0.0, artefato_tau_ms=0.3, positiva_inicial=0.0,
          limite_uV=None, semente=1):
    rnd = random.Random(semente)
    if ruido_uV is None:
        ruido_uV = 20.0 if tipo == "motor" else 0.6
    n = int((dur_ms + pre_ms) * fs / 1000)
    dt = 1000.0 / fs
    out = []
    for i in range(n):
        t = i * dt - pre_ms
        x = rnd.gauss(0, ruido_uV)
        x += hz60_uV * math.sin(2 * math.pi * 60 * (i * dt) / 1000.0)
        x += inclinacao_uV_ms * (i * dt)
        if t >= 0 and artefato_uV:
            x += artefato_uV * math.exp(-t / artefato_tau_ms)
        if tipo == "motor":
            # CMAP: negativa (para cima) seguida de positiva
            if positiva_inicial:
                x += positiva_inicial * amp_uV * math.exp(-((t - (lat_ms - 0.4)) / 0.25) ** 2)
            x -= amp_uV * math.exp(-((t - (lat_ms + 1.6)) / 1.2) ** 2) * (1 if t >= lat_ms - 0.2 else 0.0) if t >= lat_ms else 0
            x += 0.6 * amp_uV * math.exp(-((t - (lat_ms + 5.0)) / 2.0) ** 2) if t >= lat_ms else 0
        else:
            # SNAP trifásico pequeno
            x += 0.15 * amp_uV * math.exp(-((t - (lat_ms - 0.25)) / 0.2) ** 2)
            x -= amp_uV * math.exp(-((t - (lat_ms + 0.5)) / 0.3) ** 2)
            x += 0.5 * amp_uV * math.exp(-((t - (lat_ms + 1.2)) / 0.4) ** 2)
        if limite_uV is not None:
            x = max(-limite_uV, min(limite_uV, x))
        out.append(round(x, 3))
    return {"amostras": out, "fs": fs, "pre_ms": pre_ms, "tipo": tipo}
