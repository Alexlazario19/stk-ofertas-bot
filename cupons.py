"""Cupons do AliExpress recolhidos das mensagens dos canais de origem.

Só valem códigos vistos em pelo menos 2 canais diferentes nas últimas 24h:
assim entram os cupons gerais da AliExpress (ex: AFFBF01, BLACKAE2) e ficam
de fora cupons exclusivos de um canal (ex: NERD1).
"""
import re
from dataclasses import dataclass

_NUM = r"\d{1,3}(?:\.\d{3})*(?:,\d{2})?"
# "R$ 16 OFF em R$ 80: NERD1"  /  "R$ 490 OFF em R$ 3.200: VIVAAE03"
_COM_VALOR = re.compile(
    rf"R\$\s?({_NUM})\s*OFF\s*(?:em|acima de|nas compras acima de)\s*R\$\s?({_NUM})\s*:?\s*([A-Z0-9][A-Z0-9]{{3,14}})"
)
# "Cupom: AFFBF01 ou BLACKAE1 + Moedas"  /  "Usem o cupom: BLACKAE4"
_LISTA = re.compile(
    r"(?:cupo[mn]s?|c[óo]digo)\s*:?\s*((?:[A-Z0-9][A-Z0-9]{3,14}(?:\s*(?:ou|\+|,|/|e)\s*|(?=\W|$)))+)",
    re.I,
)
_CODIGO = re.compile(r"\b[A-Z0-9][A-Z0-9]{3,14}\b")
_PALAVRAS = {"OFF", "MOEDAS", "MOEDA", "APP", "ALIEXPRESS", "LINK", "CUPOM", "CUPONS", "BRL",
             "BLACK", "FRIDAY", "NOVO", "NOVOS", "PRIME"}
_MOEDAS = re.compile(r"(\d{1,4})\s*moedas", re.I)


@dataclass
class Cupom:
    codigo: str
    valor: str = ""   # "R$ 16"
    minimo: str = ""  # "R$ 80"


# Pedaços de nomes de canais/lojas: cupons com eles são exclusivos (ex: NERD1, LIBRETX56XB)
_EXCLUSIVOS = ("NERD", "ROCK", "RKM", "LIBRE", "PEPE", "LINKS", "PROMOTOP", "GPU", "KABUM", "LINKSBR")


def _valido(codigo):
    # código de cupom: maiúsculas com pelo menos um número (AFFBF01, BLACKAE2)
    if codigo in _PALAVRAS or any(p in codigo for p in _EXCLUSIVOS):
        return False
    return any(c.isdigit() for c in codigo) and any(c.isalpha() for c in codigo)


def eh_aliexpress(texto, links=()):
    return "aliexpress" in texto.lower() or any("aliexpress" in l for l in links)


def loja_do_cupom(texto, links=()):
    """'AliExpress', 'Amazon' ou None, pelo texto e pelos links da mensagem."""
    links_txt = " ".join(links).lower()
    if "aliexpress" in links_txt:
        return "AliExpress"
    if any(d in links_txt for d in ("amazon.com.br", "amzn.to", "link.amazon")):
        return "Amazon"
    if any(d in links_txt for d in ("shopee.com.br", "shope.ee", "shp.ee")):
        return "Shopee"
    t = texto.lower()
    if "aliexpress" in t:
        return "AliExpress"
    if "amazon" in t:
        return "Amazon"
    if "shopee" in t:
        return "Shopee"
    return None


def extrair(texto):
    """Devolve os cupons citados numa mensagem (sem repetir)."""
    achados = {}
    for valor, minimo, codigo in _COM_VALOR.findall(texto):
        if _valido(codigo):
            achados[codigo] = Cupom(codigo, f"R$ {valor}", f"R$ {minimo}")
    for grupo in _LISTA.findall(texto):
        for codigo in _CODIGO.findall(grupo):
            if _valido(codigo) and codigo not in achados:
                achados[codigo] = Cupom(codigo)
    return list(achados.values())


def instrucao(texto):
    """Preserva uma combinação de cupons e alternativas como veio na oferta."""
    for grupo in _LISTA.findall(texto):
        grupo = re.split(
            r"\s*\+\s*(?:\d+\s*)?moedas?\b.*$", grupo, maxsplit=1,
            flags=re.I,
        )[0].strip(" +,\n\t")
        codigos = [c.upper() for c in _CODIGO.findall(grupo) if _valido(c.upper())]
        if len(codigos) >= 2:
            return re.sub(r"\s+", " ", grupo)
    return ""


def moedas(texto):
    m = _MOEDAS.search(texto)
    return int(m.group(1)) if m else 0

