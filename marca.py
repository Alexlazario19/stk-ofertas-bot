"""Marca d'água com a foto do canal, bem clarinha, no canto inferior esquerdo."""
import io
import logging

import requests

import config

log = logging.getLogger("marca")

OPACIDADE = 0.35  # 0 = invisível, 1 = sólida
TAMANHO = 0.14    # largura da marca em relação à foto
MARGEM = 0.03     # distância da borda em relação à foto

_logo = None
_tentou = False


def _logo_do_canal():
    """Baixa a foto do canal pela API do Telegram (uma vez por execução)."""
    global _logo, _tentou
    if _tentou:
        return _logo
    _tentou = True
    try:
        from PIL import Image

        base = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}"
        chat = requests.get(f"{base}/getChat", params={"chat_id": config.TELEGRAM_CANAL}, timeout=20).json()
        file_id = chat["result"]["photo"]["big_file_id"]
        arquivo = requests.get(f"{base}/getFile", params={"file_id": file_id}, timeout=20).json()
        caminho = arquivo["result"]["file_path"]
        img = requests.get(f"https://api.telegram.org/file/bot{config.TELEGRAM_TOKEN}/{caminho}", timeout=30)
        _logo = Image.open(io.BytesIO(img.content)).convert("RGBA")
    except Exception as e:  # sem foto no canal, sem Pillow, Telegram fora...
        log.warning("Sem marca d'água (não consegui a foto do canal): %s", e)
        _logo = None
    return _logo


def _circulo(logo):
    """Recorta a foto do canal em círculo, como aparece no Telegram."""
    from PIL import Image, ImageDraw

    mascara = Image.new("L", logo.size, 0)
    ImageDraw.Draw(mascara).ellipse((0, 0, *logo.size), fill=255)
    redondo = logo.copy()
    redondo.putalpha(mascara)
    return redondo


def aplicar(imagem):
    """Recebe a foto (bytes ou URL) e devolve bytes JPEG com a marca d'água.
    Se algo der errado, devolve a imagem original."""
    if not imagem:
        return imagem
    try:
        from PIL import Image

        dados = imagem
        if isinstance(imagem, str):
            dados = requests.get(imagem, timeout=20).content
        logo = _logo_do_canal()
        if logo is None:
            return imagem
        foto = Image.open(io.BytesIO(dados)).convert("RGBA")
        if foto.width < 300:  # fotos pequenas ficam melhores ampliadas
            fator = 600 / foto.width
            foto = foto.resize((600, int(foto.height * fator)), Image.LANCZOS)

        lado = int(min(foto.size) * TAMANHO)
        # Logo em tons de cinza
        cinza = logo.convert("L").convert("RGBA")
        cinza.putalpha(logo.getchannel("A"))
        marca = _circulo(cinza).resize((lado, lado), Image.LANCZOS)
        alfa = marca.getchannel("A").point(lambda a: int(a * OPACIDADE))
        marca.putalpha(alfa)

        camada = Image.new("RGBA", foto.size, (0, 0, 0, 0))
        margem = int(min(foto.size) * MARGEM)
        # canto inferior esquerdo
        camada.paste(marca, (margem, foto.height - lado - margem), marca)
        final = Image.alpha_composite(foto, camada).convert("RGB")

        saida = io.BytesIO()
        final.save(saida, "JPEG", quality=90)
        return saida.getvalue()
    except Exception as e:
        log.warning("Não consegui aplicar a marca d'água: %s", e)
        return imagem
