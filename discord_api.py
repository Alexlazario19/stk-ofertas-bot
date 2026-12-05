"""Envia as ofertas também para um canal do Discord (via webhook)."""
import html
import json
import logging
import re

import requests

import config

log = logging.getLogger("discord")


def _para_markdown(texto_html):
    """Converte a legenda do Telegram (HTML) para o formato do Discord."""
    t = texto_html
    t = re.sub(r'<a href="([^"]+)">(.*?)</a>', lambda m: f"[{m.group(2)}]({html.unescape(m.group(1))})", t)
    t = re.sub(r"</?b>", "**", t)
    t = re.sub(r"</?i>", "*", t)
    t = re.sub(r"</?s>", "~~", t)
    t = re.sub(r"</?code>", "`", t)
    t = re.sub(r"<[^>]+>", "", t)
    return html.unescape(t)[:2000]


def postar(texto_html, imagem=None):
    if not config.DISCORD_WEBHOOK:
        return False
    if not imagem:
        log.warning("Publicacao no Discord recusada: nao ha foto do produto.")
        return False
    conteudo = _para_markdown(texto_html)
    try:
        if isinstance(imagem, bytes):
            r = requests.post(
                config.DISCORD_WEBHOOK,
                data={"payload_json": json.dumps({"content": conteudo})},
                files={"files[0]": ("oferta.jpg", imagem, "image/jpeg")},
                timeout=30,
            )
        else:
            dados = {"content": conteudo}
            if imagem:
                dados["embeds"] = [{"image": {"url": imagem}}]
            r = requests.post(config.DISCORD_WEBHOOK, json=dados, timeout=30)
    except requests.RequestException as e:
        log.error("Discord fora do ar? %s", e)
        return False
    if r.status_code >= 300:
        log.error("Discord recusou (%s): %s", r.status_code, r.text[:200])
        return False
    return True
