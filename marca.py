"""Marca d'água discreta: o texto "STK OFERTAS" em cinza no canto inferior esquerdo."""
import io
import logging

import requests

log = logging.getLogger("marca")

TEXTO = "STK OFERTAS"
OPACIDADE = 0.45   # 0 = invisível, 1 = sólida
ALTURA = 0.035     # altura da letra em relação à foto
MARGEM = 0.025     # distância da borda em relação à foto
COR = (128, 128, 128)  # cinza

FONTES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]


def _fonte(tamanho):
    from PIL import ImageFont

    for caminho in FONTES:
        try:
            return ImageFont.truetype(caminho, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(size=tamanho)


def aplicar(imagem):
    """Recebe a foto (bytes ou URL) e devolve bytes JPEG com a marca d'água.
    Se algo der errado, devolve a imagem original."""
    if not imagem:
        return imagem
    try:
        from PIL import Image, ImageDraw

        dados = requests.get(imagem, timeout=20).content if isinstance(imagem, str) else imagem
        foto = Image.open(io.BytesIO(dados)).convert("RGBA")
        if foto.width < 300:  # fotos pequenas ficam melhores ampliadas
            fator = 600 / foto.width
            foto = foto.resize((600, int(foto.height * fator)), Image.LANCZOS)

        tamanho = max(12, int(foto.height * ALTURA))
        fonte = _fonte(tamanho)
        margem = int(min(foto.size) * MARGEM)

        camada = Image.new("RGBA", foto.size, (0, 0, 0, 0))
        desenho = ImageDraw.Draw(camada)
        desenho.text((margem, foto.height - margem), TEXTO, font=fonte,
                     fill=(*COR, int(255 * OPACIDADE)), anchor="ld")
        final = Image.alpha_composite(foto, camada).convert("RGB")

        saida = io.BytesIO()
        final.save(saida, "JPEG", quality=90)
        return saida.getvalue()
    except Exception as e:
        log.warning("Não consegui aplicar a marca d'água: %s", e)
        return imagem
