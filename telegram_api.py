"""Monta as mensagens no estilo do canal e envia para o Telegram."""
import html
import logging
import random
import re

import requests

import config

log = logging.getLogger("telegram")

ASSINATURA = "📢 <b>STK OFERTAS</b>"

CHAMADAS = [
    "🔥 OFERTA QUENTE",
    "⚡ PREÇO BAIXO",
    "💥 BAIXOU!",
    "🏷️ PROMOÇÃO",
    "🚨 CORRE QUE ACABA",
    "✅ ACHADINHO",
    "🤑 VALE A PENA",
    "📉 MENOR PREÇO",
]
BOTOES = ["🛒 Comprar na {loja}", "👉 Ver na {loja}", "🔗 Garantir na {loja}"]


def _chamar(metodo, dados):
    url = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/{metodo}"
    try:
        r = requests.post(url, json=dados, timeout=30)
        resposta = r.json()
    except (requests.RequestException, ValueError) as e:
        log.error("Telegram fora do ar? %s", e)
        return False
    if not resposta.get("ok"):
        log.error("Telegram recusou (%s): %s", metodo, resposta.get("description"))
        return False
    return True


def _valor(preco):
    """'R$ 1.299,90' -> 1299.9"""
    try:
        return float(re.sub(r"[^\d,]", "", preco).replace(",", "."))
    except ValueError:
        return 0.0


def limpar_titulo(titulo, limite=110):
    """Tira menções, hashtags e restos do canal de origem e encurta o título."""
    t = re.sub(r"[@#]\w+", "", titulo)
    t = re.sub(r"\s*[|•\-–]\s*R\$.*$", "", t)  # "Produto | R$ 99" -> "Produto"
    t = re.sub(r"\s{2,}", " ", t).strip(" -|•:")
    if len(t) > limite:
        t = t[:limite].rsplit(" ", 1)[0] + "…"
    return t


def montar_mensagem(titulo, preco, loja, link, preco_antigo="", cupom=""):
    e = html.escape
    linhas = [f"<b>{random.choice(CHAMADAS)}</b>", "", f"📦 {e(limpar_titulo(titulo))}", ""]
    if preco_antigo and preco and _valor(preco_antigo) > _valor(preco) > 0:
        desconto = round(100 - _valor(preco) / _valor(preco_antigo) * 100)
        linhas.append(f"❌ <s>{e(preco_antigo)}</s>")
        linhas.append(f"💰 <b>{e(preco)}</b>  ({desconto}% OFF)")
    elif preco:
        linhas.append(f"💰 <b>{e(preco)}</b>")
    if cupom == "*":
        linhas.append("🎟️ Ative o cupom na página do produto")
    elif cupom:
        linhas.append(f"🎟️ Cupom: <code>{e(cupom)}</code>")
    botao = random.choice(BOTOES).format(loja=e(loja))
    linhas += ["", f"<a href=\"{e(link, quote=True)}\">{botao}</a>", "", ASSINATURA]
    return "\n".join(linhas)


def postar(texto, imagem="", link=""):
    if imagem:
        ok = _chamar(
            "sendPhoto",
            {"chat_id": config.TELEGRAM_CANAL, "photo": imagem, "caption": texto[:1024],
             "parse_mode": "HTML"},
        )
        if ok:
            return True
        log.info("Imagem falhou, mandando só o texto.")
    dados = {"chat_id": config.TELEGRAM_CANAL, "text": texto, "parse_mode": "HTML"}
    if link:
        # Prévia grande do produto (foto da própria loja) em cima do texto
        dados["link_preview_options"] = {
            "url": link, "prefer_large_media": True, "show_above_text": True,
        }
    return _chamar("sendMessage", dados)


def avisar_admin(texto):
    if not config.TELEGRAM_ADMIN_ID:
        return
    _chamar("sendMessage", {"chat_id": config.TELEGRAM_ADMIN_ID, "text": "🤖 " + texto})
