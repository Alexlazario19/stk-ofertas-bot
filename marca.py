"""Marca d'água discreta: o texto "STK OFERTAS" em cinza no canto inferior esquerdo."""
import io
import logging
import math

import requests

log = logging.getLogger("marca")

TEXTO = "STK OFERTAS"
OPACIDADE = 0.45   # 0 = invisível, 1 = sólida
ALTURA = 0.035     # altura da letra em relação à foto
MARGEM = 0.025     # distância da borda em relação à foto
COR = (128, 128, 128)  # cinza
MAX_DIMENSAO = 4096
MAX_PIXELS = 40_000_000
MAX_BYTES_TELEGRAM = 9_500_000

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
    """Normaliza a foto para o Telegram e aplica a marca d'água discreta."""
    if not imagem:
        return None
    try:
        from PIL import Image, ImageDraw, ImageOps

        dados = requests.get(imagem, timeout=20).content if isinstance(imagem, str) else imagem
        original = Image.open(io.BytesIO(dados))
        if original.width * original.height > MAX_PIXELS:
            raise ValueError(f"imagem grande demais ({original.width}x{original.height})")
        original = ImageOps.exif_transpose(original)
        if original.mode in ("RGBA", "LA") or "transparency" in original.info:
            rgba = original.convert("RGBA")
            fundo = Image.new("RGBA", rgba.size, "white")
            fundo.alpha_composite(rgba)
            foto = fundo.convert("RGB")
        else:
            foto = original.convert("RGB")

        foto.thumbnail((MAX_DIMENSAO, MAX_DIMENSAO), Image.Resampling.LANCZOS)
        largura, altura = foto.size
        proporcao = largura / altura
        if proporcao > 20:
            nova_altura = math.ceil(largura / 20)
            tela = Image.new("RGB", (largura, nova_altura), "white")
            tela.paste(foto, (0, (nova_altura - altura) // 2))
            foto = tela
        elif proporcao < 1 / 20:
            nova_largura = math.ceil(altura / 20)
            tela = Image.new("RGB", (nova_largura, altura), "white")
            tela.paste(foto, ((nova_largura - largura) // 2, 0))
            foto = tela

        def gerar_jpeg(base, qualidade):
            final = base.convert("RGBA")
            tamanho = max(12, int(final.height * ALTURA))
            margem = int(min(final.size) * MARGEM)
            camada = Image.new("RGBA", final.size, (0, 0, 0, 0))
            desenho = ImageDraw.Draw(camada)
            desenho.text((margem, final.height - margem), TEXTO, font=_fonte(tamanho),
                         fill=(*COR, int(255 * OPACIDADE)), anchor="ld")
            saida = io.BytesIO()
            Image.alpha_composite(final, camada).convert("RGB").save(
                saida, "JPEG", quality=qualidade, optimize=True
            )
            return saida.getvalue()

        for limite, qualidade in ((MAX_DIMENSAO, 88), (3072, 84), (2048, 80)):
            candidato = foto.copy()
            candidato.thumbnail((limite, limite), Image.Resampling.LANCZOS)
            dados_jpeg = gerar_jpeg(candidato, qualidade)
            if len(dados_jpeg) <= MAX_BYTES_TELEGRAM:
                return dados_jpeg
        raise ValueError("não foi possível reduzir a foto ao limite do Telegram")
    except Exception as e:
        log.warning("Não consegui aplicar a marca d'água: %s", e)
        return None


TEMAS = {
    # degradê (topo -> base) e cor do valor do cupom
    "AliExpress": ((230, 40, 40), (245, 130, 20), (220, 40, 30)),
    "Amazon": ((19, 25, 33), (35, 47, 62), (230, 120, 0)),
}


def arte_cupons(validos, titulo="CUPONS ALIEXPRESS", tema="AliExpress"):
    """Imagem 1080x1080 com os cupons (código, valor e compra mínima)."""
    try:
        from PIL import Image, ImageDraw

        L = 1080
        img = Image.new("RGB", (L, L))
        d = ImageDraw.Draw(img)
        topo, base, destaque = TEMAS.get(tema, TEMAS["AliExpress"])
        for y in range(L):
            t = y / L
            d.line([(0, y), (L, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(topo, base)))
        branco, escuro = (255, 255, 255), (40, 20, 10)
        d.text((L // 2, 110), titulo, font=_fonte(78), fill=branco, anchor="mm")
        d.text((L // 2, 185), "toque no código no post para copiar", font=_fonte(32), fill=branco, anchor="mm")

        itens = validos[:6]
        altura, topo = 112, 250
        for i, (codigo, valor, minimo) in enumerate(itens):
            y = topo + i * (altura + 18)
            d.rounded_rectangle((70, y, L - 70, y + altura), 26, fill=branco)
            # "ticket": círculos recortados nas laterais
            for x in (70, L - 70):
                d.ellipse((x - 20, y + altura // 2 - 20, x + 20, y + altura // 2 + 20),
                          fill=img.getpixel((5, y + altura // 2)))
            d.text((115, y + altura // 2), codigo, font=_fonte(52), fill=escuro, anchor="lm")
            if valor:
                d.text((L - 115, y + 38), f"{valor} OFF", font=_fonte(40), fill=destaque, anchor="rm")
                if minimo:
                    d.text((L - 115, y + 82), f"acima de {minimo}", font=_fonte(28), fill=(110, 110, 110), anchor="rm")
            else:
                d.text((L - 115, y + altura // 2), "veja o valor no app", font=_fonte(28),
                       fill=(110, 110, 110), anchor="rm")
        d.text((L // 2, L - 70), "STK OFERTAS  •  t.me/STKOFERTAS", font=_fonte(38), fill=branco, anchor="mm")

        saida = io.BytesIO()
        img.save(saida, "JPEG", quality=92)
        return saida.getvalue()
    except Exception as e:
        log.warning("Não consegui gerar a arte dos cupons: %s", e)
        return None
