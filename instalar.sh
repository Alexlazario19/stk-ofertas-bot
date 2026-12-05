#!/usr/bin/env bash
# Instala o bot na VM (Ubuntu). Rode dentro da pasta do bot:  bash instalar.sh
set -e
cd "$(dirname "$0")"
PASTA="$(pwd)"

echo "==> Instalando Python e dependências do sistema..."
sudo apt-get update -y
sudo apt-get install -y python3 python3-venv python3-pip

echo "==> Criando ambiente Python..."
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

echo "==> Instalando o navegador (para o Mercado Livre)..."
.venv/bin/python -m playwright install --with-deps chromium

if [ ! -f .env ]; then
  cp .env.example .env
  echo "==> Criei o arquivo .env. Preencha com: nano .env"
fi

echo "==> Agendando o bot para rodar a cada 10 minutos..."
LINHA="*/10 * * * * cd $PASTA && .venv/bin/python bot.py >> $PASTA/bot.log 2>&1"
( crontab -l 2>/dev/null | grep -v "bot.py" ; echo "$LINHA" ) | crontab -

echo
echo "Pronto! Próximos passos:"
echo "  1. nano .env                         (preencha seus dados)"
echo "  2. .venv/bin/python bot.py --verificar"
echo "  3. .venv/bin/python bot.py --teste   (simula sem postar)"
echo "  Para ver o que o bot está fazendo:  tail -f bot.log"
