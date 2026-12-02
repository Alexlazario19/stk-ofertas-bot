"""Monta as mensagens no estilo do canal e envia para o Telegram."""
import logging
import requests

import config
import descricoes

log = logging.getLogger("telegram")

def _chamar(metodo, dados, arquivos=None):
    url = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/{metodo}"
    try:
        if arquivos:
            r = requests.post(url, data=dados, files=arquivos, timeout=60)
        else:
            r = requests.post(url, json=dados, timeout=30)
        resposta = r.json()
    except (requests.RequestException, ValueError) as e:
        log.error("Telegram fora do ar? %s", e)
        return False
    if not resposta.get("ok"):
        log.error("Telegram recusou (%s): %s", metodo, resposta.get("description"))
        return False
    return True


def montar_mensagem(titulo, preco, loja, link, preco_antigo="", cupom="", preco_app="",
                    cupom_texto="", preco_cupom="", moedas=0, cupons_dia=(), prime="",
                    preco_pix="", parcelas="", cupom_instrucao="", tributos_inclusos=False,
                    preco_historico=""):
    return descricoes.montar(titulo, preco, loja, link, preco_antigo, cupom, preco_app=preco_app,
                             cupom_texto=cupom_texto, preco_cupom=preco_cupom,
                             moedas=moedas, cupons_dia=cupons_dia, prime=prime,
                             preco_pix=preco_pix, parcelas=parcelas,
                             cupom_instrucao=cupom_instrucao,
                             tributos_inclusos=tributos_inclusos,
                             preco_historico=preco_historico)


def limpar_titulo(titulo, limite=110):
    return descricoes.nome_curto(titulo, limite)


def postar(texto, imagem="", link=""):
    silencio = {"disable_notification": True} if config.SILENCIOSO else {}
    if imagem:
        dados = {"chat_id": config.TELEGRAM_CANAL, "caption": texto, "parse_mode": "HTML", **silencio}
        if isinstance(imagem, bytes):
            ok = _chamar("sendPhoto", dados, {"photo": ("produto.jpg", imagem, "image/jpeg")})
        else:
            ok = _chamar("sendPhoto", {**dados, "photo": imagem})
            if not ok and isinstance(imagem, str):
                # Alguns hosts recusam a leitura direta da foto pelo Telegram.
                # Baixa a imagem na VPS e reenvia como arquivo.
                try:
                    r = requests.get(imagem, headers={"User-Agent": config.USER_AGENT}, timeout=(5, 15))
                    if r.status_code == 200 and r.headers.get("content-type", "").lower().startswith("image/") and len(r.content) > 2000:
                        ok = _chamar("sendPhoto", dados, {"photo": ("produto.jpg", r.content, "image/jpeg")})
                except requests.RequestException as e:
                    log.warning("Não consegui baixar a foto para reenviar: %s", e)
        if ok:
            return True
        log.info("Imagem falhou, mandando só o texto.")
    dados = {
        "chat_id": config.TELEGRAM_CANAL, "text": texto, "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True}, **silencio,
    }
    return _chamar("sendMessage", dados)


def avisar_admin(texto):
    if not config.TELEGRAM_ADMIN_ID:
        return
    _chamar("sendMessage", {"chat_id": config.TELEGRAM_ADMIN_ID, "text": "🤖 " + texto})

