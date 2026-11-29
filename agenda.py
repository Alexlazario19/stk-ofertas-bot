"""Modo de postagem conforme o horário e as datas de grandes promoções.

- "evento": semana da Black Friday até a Cyber Monday, 11/11, 12/12, 15/03 e
  as datas extras em DATAS_EVENTO -> mais posts e sem horário de silêncio.
- "noite": entre SILENCIO_INICIO e SILENCIO_FIM (horário de Brasília) ->
  no máximo 1 post por execução, só descontos altos e sem som de notificação.
- "normal": o resto do tempo.
"""
import datetime as dt
from zoneinfo import ZoneInfo

import config

FUSO = ZoneInfo("America/Sao_Paulo")
DATAS_FIXAS = [(11, 11), (12, 12), (3, 15)]  # 11.11, 12.12 e Dia do Consumidor


def agora():
    return dt.datetime.now(FUSO)


def black_friday(ano):
    """Quarta sexta-feira de novembro."""
    primeiro = dt.date(ano, 11, 1)
    primeira_sexta = primeiro + dt.timedelta(days=(4 - primeiro.weekday()) % 7)
    return primeira_sexta + dt.timedelta(weeks=3)


def _datas_extras():
    """DATAS_EVENTO="2027-07-08..2027-07-10,2027-09-15" -> lista de (inicio, fim)."""
    periodos = []
    for parte in config.DATAS_EVENTO.split(","):
        parte = parte.strip()
        if not parte:
            continue
        inicio, _, fim = parte.partition("..")
        try:
            a = dt.date.fromisoformat(inicio.strip())
            b = dt.date.fromisoformat((fim or inicio).strip())
        except ValueError:
            continue
        periodos.append((a, b))
    return periodos


def em_evento(dia):
    bf = black_friday(dia.year)
    if bf - dt.timedelta(days=4) <= dia <= bf + dt.timedelta(days=3):  # segunda até Cyber Monday
        return True
    if (dia.month, dia.day) in DATAS_FIXAS:
        return True
    return any(a <= dia <= b for a, b in _datas_extras())


def modo(momento=None):
    momento = momento or agora()
    if em_evento(momento.date()):
        return "evento"
    inicio, fim = config.SILENCIO_INICIO, config.SILENCIO_FIM
    hora = momento.hour
    noite = (inicio <= hora < fim) if inicio < fim else (hora >= inicio or hora < fim)
    return "noite" if noite else "normal"
