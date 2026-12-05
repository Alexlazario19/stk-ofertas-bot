"""Lê as configurações do arquivo .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

PASTA = Path(__file__).resolve().parent
load_dotenv(PASTA / ".env")


def _txt(nome, padrao=""):
    return os.getenv(nome, padrao).strip()


def _int(nome, padrao):
    try:
        return int(_txt(nome, str(padrao)))
    except ValueError:
        return padrao


TELEGRAM_TOKEN = _txt("TELEGRAM_TOKEN")
TELEGRAM_CANAL = _txt("TELEGRAM_CANAL")
TELEGRAM_ADMIN_ID = _txt("TELEGRAM_ADMIN_ID")
# Opcional: webhook de um canal do Discord para receber as mesmas ofertas
DISCORD_WEBHOOK = _txt("DISCORD_WEBHOOK")

FEEDS = [f.strip() for f in _txt("FEEDS").split(",") if f.strip()]
# Canais públicos do Telegram de onde puxar ofertas (ex: canal1,canal2)
CANAIS_FONTE = [c.strip() for c in _txt("CANAIS_FONTE").split(",") if c.strip()]

AMAZON_TAG = _txt("AMAZON_TAG")

SHOPEE_APP_ID = _txt("SHOPEE_APP_ID")
SHOPEE_SECRET = _txt("SHOPEE_SECRET")
SHOPEE_BUSCA = _txt("SHOPEE_BUSCA", "1") == "1" and bool(SHOPEE_APP_ID and SHOPEE_SECRET)
SHOPEE_DESCONTO_MIN = _int("SHOPEE_DESCONTO_MIN", 10)
SHOPEE_PRECO_MIN = _int("SHOPEE_PRECO_MIN", 15)
SHOPEE_BUSCAS_POR_RODADA = _int("SHOPEE_BUSCAS_POR_RODADA", 3)
SHOPEE_POR_RODADA = _int("SHOPEE_POR_RODADA", 1)

ALI_APP_KEY = _txt("ALI_APP_KEY")
ALI_APP_SECRET = _txt("ALI_APP_SECRET")
ALI_TRACKING_ID = _txt("ALI_TRACKING_ID")
# Busca própria de produtos em alta no AliExpress (além dos canais)
ALI_BUSCA = _txt("ALI_BUSCA", "1") == "1" and bool(_txt("ALI_APP_KEY"))
ALI_DESCONTO_MIN = _int("ALI_DESCONTO_MIN", 7)  # queda mínima real vs. histórico próprio
ALI_BUSCAS_POR_RODADA = _int("ALI_BUSCAS_POR_RODADA", 2)  # temas pesquisados em cada rodada
ALI_POR_RODADA = _int("ALI_POR_RODADA", 2)  # quantas ofertas da busca por rodada

ML_ATIVO = _txt("ML_ATIVO", "1") == "1"
ML_ETIQUETA = _txt("ML_ETIQUETA")
ML_DESCONTO_MIN = _int("ML_DESCONTO_MIN", 5)  # filtro mais leve só para o Mercado Livre
ML_PRECO_MIN = _int("ML_PRECO_MIN", 15)  # piso próprio do ML; demais lojas mantêm PRECO_MIN
ML_SESSAO = PASTA / "ml_sessao.json"

MAX_POR_RODADA = _int("MAX_POR_RODADA", 1)
INTERVALO_POSTS = _int("INTERVALO_POSTS", 30)
# Horário de silêncio (horário de Brasília) e datas de grandes promoções
SILENCIO_INICIO = _int("SILENCIO_INICIO", 0)   # 0h
SILENCIO_FIM = _int("SILENCIO_FIM", 7)         # até 7h
NOITE_DESCONTO_MIN = _int("NOITE_DESCONTO_MIN", 50)  # % mínimo de desconto de madrugada
DATAS_EVENTO = _txt("DATAS_EVENTO")  # ex: 2027-07-08..2027-07-10 (Prime Day)
LIMITE_TOTAL = 0       # 0 = sem limite total por conferência (ajustado pelo modo)
SILENCIOSO = False     # posts sem som de notificação (ajustado pelo modo)
DESCONTO_MIN = 0       # desconto mínimo para qualquer oferta (ajustado pelo modo)
# Filtro de qualidade: só ofertas que valem a pena
PRECO_MIN = _int("PRECO_MIN", 30)              # ignora produtos abaixo de R$ X
DESCONTO_MIN_CANAIS = _int("DESCONTO_MIN_CANAIS", 20)  # % mínimo quando o canal informa o preço antigo
ALI_VENDAS_MIN = _int("ALI_VENDAS_MIN", 20)  # vendas mínimas na busca do AliExpress
# Intervalo mínimo entre posts de "CUPONS ALIEXPRESS ATIVOS"
CUPONS_INTERVALO_HORAS = _int("CUPONS_INTERVALO_HORAS", 4)
# Só posta eletrônicos e parecidos (0 = posta qualquer categoria)
SO_ELETRONICOS = _txt("SO_ELETRONICOS", "1") == "1"
POSTAR_OUTRAS_LOJAS = _txt("POSTAR_OUTRAS_LOJAS", "0") == "1"

BANCO = PASTA / "ofertas.db"

# Navegador "de verdade" para os sites não recusarem as requisições
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
