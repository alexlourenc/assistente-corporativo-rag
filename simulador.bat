@echo off
chcp 65001 >nul
rem Abre o simulador no navegador. Precisa da chave preenchida no arquivo .env
cd /d "%~dp0"
if not exist data mkdir data
findstr /r /c:"^OPENAI_API_KEY=..*" .env >nul 2>&1 || (echo Preencha OPENAI_API_KEY no arquivo .env e rode de novo. & pause & exit /b 1)
if not exist .venv\Scripts\python.exe (echo Criando o ambiente... & python -m venv .venv || goto erro)
echo Conferindo as dependencias. A primeira vez demora alguns minutos...
.venv\Scripts\python.exe -m pip install -q -r requirements.txt > data\simulador.log 2>&1 || goto erro
if not exist data\chroma\chroma.sqlite3 (
  echo Indexando os chunks...
  .venv\Scripts\python.exe -m assistente indexar >> data\simulador.log 2>&1 || goto erro
)
echo.
echo O simulador vai abrir no navegador. Para encerrar, feche esta janela.
.venv\Scripts\python.exe -m streamlit run simulador.py --server.address localhost
pause
exit /b 0
:erro
if exist data\simulador.log type data\simulador.log
echo.
echo Algo falhou. O detalhe esta em data\simulador.log
pause
exit /b 1
