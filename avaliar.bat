@echo off
chcp 65001 >nul
rem Prepara o ambiente e roda a avaliacao. Precisa da chave preenchida no arquivo .env
cd /d "%~dp0"
if not exist data mkdir data
findstr /r /c:"^OPENAI_API_KEY=..*" .env >nul 2>&1 || (echo Preencha OPENAI_API_KEY no arquivo .env e rode de novo. & pause & exit /b 1)
if not exist .venv\Scripts\python.exe (echo Criando o ambiente... & python -m venv .venv || goto erro)
echo Instalando as dependencias. A primeira vez demora alguns minutos...
.venv\Scripts\python.exe -m pip install -q -r requirements.txt > data\execucao.log 2>&1 || goto erro
echo Indexando os chunks...
.venv\Scripts\python.exe -m assistente indexar >> data\execucao.log 2>&1 || goto erro
echo Rodando as 12 perguntas...
.venv\Scripts\python.exe -m avaliacao.executar >> data\execucao.log 2>&1 || goto erro
type data\execucao.log
echo.
echo Pronto. As evidencias estao em reports\evidencias.md
pause
exit /b 0
:erro
if exist data\execucao.log type data\execucao.log
echo.
echo Algo falhou. O detalhe esta em data\execucao.log
pause
exit /b 1
