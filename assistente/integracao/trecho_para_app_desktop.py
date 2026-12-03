# Trecho para colar no app_desktop.pyw do Neuro+ (perto do início, depois dos imports).
# Sobe o Assistente junto com o Neuro+, sem segunda janela de console.
# Troque o caminho abaixo pela pasta onde ficou o "assistente".
import sys
CAMINHO_ASSISTENTE = r"C:\Users\Usuario\Downloads\Arquivo (2)\assistente"
if CAMINHO_ASSISTENTE not in sys.path:
    sys.path.insert(0, CAMINHO_ASSISTENTE)
try:
    from servidor import iniciar as iniciar_assistente
    iniciar_assistente(em_thread=True)          # fica em http://127.0.0.1:8765
except OSError:
    pass                                         # já estava no ar: tudo bem

# Depois, em cada onda que o Neuro+ capturar do Neuro-MEP-Micro:
# from integracao.enviar_traco import enviar
# r = enviar(amostras_uV, fs=taxa_hz, pre_ms=pre_estimulo_ms, estudo_id="mediano_motor", ponto="punho",
#            intensidade_mA=corrente, sensibilidade="2 mV/div", varredura="2 ms/div")
# r["analise"]["veredito"]  ->  "PODE GUARDAR", "INVESTIGAR" ou "REFAZER"
