@echo off
REM Abre o Assistente Neuro+ mostrando o console (bom para ver erros).
REM A chave da IA NAO fica aqui: ela vem da variavel de ambiente ANTHROPIC_API_KEY do Windows.
cd /d "%~dp0"
set PY=C:\Users\Usuario\AppData\Local\Programs\Python\Python312\python.exe
if not exist "%PY%" set PY=python
"%PY%" iniciar_assistente.pyw
pause
