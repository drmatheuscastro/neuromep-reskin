"""Abre o Assistente Neuro+ numa janela própria (Windows, macOS ou Linux).

Dois cliques neste arquivo: sobe o servidor local e abre a tela do app.
Se o servidor já estiver no ar (por exemplo, iniciado de dentro do Neuro+), só abre a janela.
"""
import os
import shutil
import socket
import subprocess
import sys
import time
import webbrowser

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
PORTA = int(os.environ.get("NEUROPLUS_PORTA", "8765"))
URL = "http://127.0.0.1:%d" % PORTA


def ja_no_ar():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORTA)) == 0


def navegador_modo_app():
    candidatos = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for nome in ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser"):
        achado = shutil.which(nome)
        if achado:
            candidatos.append(achado)
    for c in candidatos:
        if c and os.path.isfile(c):
            return c
    return None


def abrir_janela():
    nav = navegador_modo_app()
    if nav:
        perfil = os.path.join(AQUI, ".perfil_janela")
        subprocess.Popen([nav, "--app=" + URL, "--user-data-dir=" + perfil, "--window-size=1500,950"])
    else:
        webbrowser.open(URL)


if __name__ == "__main__":
    if ja_no_ar():
        abrir_janela()
        sys.exit(0)
    from servidor import iniciar
    srv = iniciar(PORTA, em_thread=True)
    time.sleep(0.6)
    abrir_janela()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        srv.shutdown()
