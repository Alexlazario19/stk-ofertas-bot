"""Lê os feeds RSS e transforma cada item em uma Oferta."""
import calendar
import html
import logging
import re
import time
from dataclasses import dataclass

import feedparser
import requests

import config
import cupons

# (Cupom, canal, loja) vistos nesta rodada; o bot guarda no banco
CUPONS_VISTOS = []

log = logging.getLogger("fontes")

# Ignora ofertas mais velhas que isso (provavelmente já acabaram)
IDADE_MAXIMA_HORAS = 6

_PRECO = re.compile(r"R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{2})?")
_IMG = re.compile(r"<img[^>]+src=[\"']([^\"']+)", re.I)
_TAGS = re.compile(r"<[^>]+>")


@dataclass
class Oferta:
    id: str
    titulo: str
    link: str
    preco: str = ""
    imagem: str = ""
    preco_antigo: str = ""
    cupom: str = ""
    # Preenchidos quando a oferta já vem pronta da API da loja
    loja: str = ""
    link_afiliado: str = ""
    chave: str = ""
    preco_app: str = ""  # preço no app (AliExpress), quando menor
    cupom_texto: str = ""  # ex: "R$ 30,00 OFF acima de R$ 200,00"
    preco_cupom: str = ""  # preço final estimado com o cupom
    desconto: int = 0
    vendas: int = 0
    moedas: int = 0  # moedas do AliExpress citadas no canal de origem
    preco_pix: str = ""  # preço no Pix, quando menor que o normal
    parcelas: str = ""  # ex: "12x R$ 49,99 sem juros"


def _texto(valor):
    return html.unescape(_TAGS.sub(" ", valor or "")).strip()


def _imagem(item):
    for campo in ("media_content", "media_thumbnail"):
        for m in item.get(campo) or []:
            if m.get("url"):
                return m["url"]
    for enc in item.get("enclosures") or []:
        if (enc.get("type") or "").startswith("image") and enc.get("href"):
            return enc["href"]
    for campo in ("summary", "description"):
        achado = _IMG.search(item.get(campo) or "")
        if achado:
            return html.unescape(achado.group(1))
    return ""


def _recente(item):
    data = item.get("published_parsed") or item.get("updated_parsed")
    if not data:
        return True
    idade = time.time() - calendar.timegm(data)
    return idade < IDADE_MAXIMA_HORAS * 3600


def ler_feed(url):
    try:
        r = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=25)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning("Feed indisponível %s: %s", url, e)
        return []
    feed = feedparser.parse(r.content)
    ofertas = []
    for item in feed.entries:
        if not item.get("link") or not _recente(item):
            continue
        titulo = _texto(item.get("title"))
        preco = _PRECO.search(titulo) or _PRECO.search(_texto(item.get("summary")))
        ofertas.append(
            Oferta(
                id=item.get("id") or item.get("guid") or item["link"],
                titulo=titulo,
                link=item["link"],
                preco=preco.group(0) if preco else "",
                imagem=_imagem(item),
            )
        )
    log.info("%d ofertas recentes em %s", len(ofertas), url)
    return ofertas


# ----------------------------------------------------------------------------
# Canais públicos do Telegram (página https://t.me/s/<canal>)
# ----------------------------------------------------------------------------
_POST = re.compile(r'data-post="([^"]+)"')
_TEXTO_MSG = re.compile(
    r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', re.S
)
_DATA = re.compile(r'<time[^>]+datetime="([^"]+)"')
_HREF = re.compile(r'href="([^"]+)"')
_PRECO_POR = re.compile(r"por\s*:?\s*(?:apenas\s*)?(R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{2})?)", re.I)
# Preço antigo: "De R$ 200" ou "R$ 1.049 por R$ 879"
_PRECO_DE = re.compile(
    r"\bde\s*:?\s*(R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{2})?)"
    r"|(R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{2})?)\s*por\b",
    re.I,
)
# Código de cupom em MAIÚSCULAS logo depois da palavra "cupom" (ex: "Cupom: NERD10")
_CUPOM = re.compile(r"(?i:cupo[mn])\s*:?\s*([A-Z0-9][A-Z0-9_-]{3,19})\b")
# Preço no Pix: "R$ 399,90 no Pix" / "Pix: R$ 399,90" / "à vista no Pix R$ 399"
_PRECO_PIX = re.compile(
    r"(?:(?:no|via|pelo)\s+pix\s*:?\s*(R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{2})?))"
    r"|(?:(R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{2})?)\s*(?:no|via|pelo|à vista.{0,10})\s*pix)"
    r"|(?:pix\s*:?\s*(R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{2})?))",
    re.I,
)
# Parcelamento: "12x R$ 49,99 sem juros" / "em até 10x de R$ 59,99"
_PARCELAS = re.compile(
    r"(\d{1,2})x\s*(?:de\s*)?(R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{2})?)\s*(sem juros)?",
    re.I,
)


def _linhas(html_msg):
    texto = re.sub(r"<br\s*/?>", "\n", html_msg)
    texto = html.unescape(_TAGS.sub("", texto))
    return [l.strip() for l in texto.splitlines() if l.strip()]


def _titulo(linhas):
    """Nome do produto: entre as primeiras linhas de texto, a mais descritiva.
    Evita pegar chamadas do canal de origem como "Precinho Black Label"."""
    candidatas = []
    for linha in linhas[:6]:
        if "http" in linha or len(re.findall(r"[A-Za-zÀ-ú]", linha)) < 4:
            continue
        if re.search(r"R\$|cupom|off\b|%", linha, re.I) and len(linha.split()) < 6:
            continue  # linha de preço/cupom
        if re.search(r"\d+\s?%\s?off|R\$\s?\d+\s?off|\bcupo[mn]\b|acima de R\$", linha, re.I):
            continue  # condição de cupom ("15% OFF acima de R$ 100")
        # tira emojis e símbolos do começo ("🔥🔥 Fone..." -> "Fone...")
        candidatas.append(re.sub(r"^[^\wÀ-ú]+", "", linha)[:150])
        if len(candidatas) == 3:
            break
    if not candidatas:
        return ""
    # nomes de produto são longos e trazem marca/modelo/números
    return max(candidatas, key=lambda l: len(l.split()) + 2 * bool(re.search(r"\d", l)))


def _escolher_link(hrefs):
    from lojas import identificar_loja

    externos = [
        html.unescape(h) for h in hrefs
        if h.startswith("http") and "t.me/" not in h and "telegram." not in h
    ]
    for h in externos:
        if identificar_loja(h):
            return h
    return externos[0] if externos else ""


def _antigo(achado, preco):
    if not achado:
        return ""
    valor = achado.group(1) or achado.group(2)
    return valor if valor != preco else ""


def ler_canal(canal):
    canal = canal.strip().lstrip("@").replace("https://t.me/", "").strip("/")
    url = f"https://t.me/s/{canal}"
    try:
        r = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=25)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning("Uma das fontes está indisponível: %s", type(e).__name__)
        return []
    pagina = r.text
    marcas = list(_POST.finditer(pagina))
    ofertas = []
    for i, m in enumerate(marcas):
        bloco = pagina[m.start(): marcas[i + 1].start() if i + 1 < len(marcas) else len(pagina)]
        data = _DATA.search(bloco)
        if data:
            try:
                # o Telegram informa o horário em UTC
                quando = calendar.timegm(time.strptime(data.group(1)[:19], "%Y-%m-%dT%H:%M:%S"))
                if time.time() - quando > IDADE_MAXIMA_HORAS * 3600:
                    continue
            except ValueError:
                pass
        texto_html = _TEXTO_MSG.search(bloco)
        if not texto_html:
            continue
        linhas = _linhas(texto_html.group(1))
        hrefs = _HREF.findall(texto_html.group(1))
        texto = "\n".join(linhas)
        # Cupons do AliExpress e da Amazon citados no canal (inclusive em posts só de cupom)
        loja_cupom = cupons.loja_do_cupom(texto, hrefs)
        if loja_cupom:
            for c in cupons.extrair(texto):
                CUPONS_VISTOS.append((c, canal, loja_cupom))
        link = _escolher_link(hrefs)
        titulo = _titulo(linhas)
        if not link or not titulo:
            continue
        preco_por = _PRECO_POR.search(texto)
        todos_precos = _PRECO.findall(texto)
        antigo = _PRECO_DE.search(texto)
        def _valor_preco(p):
            n = re.sub(r"[^\d,.]", "", p)
            return float(n.replace(".", "").replace(",", ".")) if n else 0

        # Exclui preços de parcela e Pix (ficam separados no post)
        parc_match = _PARCELAS.search(texto)
        pix_match = _PRECO_PIX.search(texto)
        excluir = set()
        if parc_match:
            excluir.add(parc_match.group(2))
        if pix_match:
            excluir.add(pix_match.group(1) or pix_match.group(2) or pix_match.group(3) or "")
        excluir.discard("")
        precos_reais = [p for p in todos_precos if p not in excluir]
        if not precos_reais:
            precos_reais = todos_precos

        if preco_por:
            preco = preco_por.group(1)
        elif len(precos_reais) >= 2:
            # Vários preços: o menor é o preço real (canal de ofertas)
            ordenados = sorted(precos_reais, key=_valor_preco)
            preco = ordenados[0]
        else:
            preco = precos_reais[0] if precos_reais else ""

        # Preço antigo: regex "de R$..." ou, se não achou, o maior preço do texto
        preco_antigo = _antigo(antigo, preco)
        if not preco_antigo and len(precos_reais) >= 2:
            maior = max(precos_reais, key=_valor_preco)
            if maior != preco and _valor_preco(maior) > _valor_preco(preco):
                preco_antigo = maior

        cupom = _CUPOM.search(texto)
        # Pix e parcelamento
        pix = _PRECO_PIX.search(texto)
        preco_pix = ""
        if pix:
            preco_pix = pix.group(1) or pix.group(2) or pix.group(3) or ""
        parc = _PARCELAS.search(texto)
        parcelas = ""
        if parc:
            qtd = int(parc.group(1))
            val_parcela = _valor_preco(parc.group(2))
            total_parcelas = qtd * val_parcela
            # Calcula se é sem juros: total das parcelas ≈ preço (tolerância de 1%)
            preco_num = _valor_preco(preco) if preco else 0
            if parc.group(3):
                sem_juros = " sem juros"
            elif preco_num > 0 and abs(total_parcelas - preco_num) / preco_num <= 0.01:
                sem_juros = " sem juros"
            else:
                sem_juros = ""
            parcelas = f"{parc.group(1)}x {parc.group(2)}{sem_juros}"
        ofertas.append(
            Oferta(
                id=f"tg:{m.group(1)}",
                titulo=titulo,
                link=link,
                preco=preco,
                imagem="",
                preco_antigo=preco_antigo,
                cupom=cupom.group(1).upper() if cupom
                else ("*" if re.search(r"com\s+cupo|aplique o cupo|ative o cupo", texto, re.I) else ""),
                moedas=cupons.moedas(texto),
                preco_pix=preco_pix,
                parcelas=parcelas,
            )
        )
    ofertas.reverse()  # mais novas primeiro
    log.info("%d ofertas recentes em uma das fontes", len(ofertas))
    return ofertas


# ----------------------------------------------------------------------------
# Busca própria no AliExpress (produtos em alta, já com link de afiliado)
# ----------------------------------------------------------------------------
TEMAS_ALIEXPRESS = [
    "fone bluetooth", "smartwatch", "carregador turbo", "power bank", "mouse gamer",
    "teclado mecânico", "headset gamer", "caixa de som bluetooth", "lâmpada led inteligente",
    "câmera de segurança wifi", "ssd nvme", "kit chaves de precisão", "suporte celular carro",
    "cabo usb c", "tv box", "controle bluetooth", "aspirador portátil", "microfone usb",
    "webcam full hd", "hub usb c", "fita led rgb", "roteador wifi", "tablet", "mini projetor",
    "cadeira gamer", "placa de vídeo", "gpu", "suporte monitor",
]


def _reais(valor):
    try:
        v = float(str(valor).replace(",", "."))
    except ValueError:
        return ""
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _numero_brl(valor):
    """'R$30,00' / 'BRL 30.00' / '30' -> (30.0, eh_reais). Só confia em reais."""
    texto = str(valor or "").strip()
    if not texto:
        return 0.0, False
    reais = "R$" in texto or "BRL" in texto.upper()
    estrangeira = any(m in texto.upper() for m in ("US$", "USD", "$US", "€", "EUR"))
    numero = re.sub(r"[^\d,.]", "", texto)
    if "," in numero and "." in numero:
        numero = numero.replace(".", "").replace(",", ".")
    else:
        numero = numero.replace(",", ".")
    try:
        return float(numero), reais and not estrangeira
    except ValueError:
        return 0.0, False


def _calcular_cupom(info, preco):
    """Texto do cupom e preço final estimado, só quando os valores vêm em reais."""
    valor, valor_brl = _numero_brl(info.get("code_value"))
    minimo, minimo_brl = _numero_brl(info.get("code_mini_spend"))
    if not (valor_brl and valor > 0) or (info.get("code_mini_spend") and not minimo_brl):
        return "", ""
    texto = f"{_reais(valor)} OFF" + (f" acima de {_reais(minimo)}" if minimo else "")
    if preco >= minimo and preco > valor:
        return texto, _reais(preco - valor)
    return texto, ""


def ofertas_aliexpress():
    from lojas import buscar_aliexpress

    if not config.ALI_BUSCA:
        return []
    # Muda de tema a cada rodada (a cada ~5 min)
    tema = TEMAS_ALIEXPRESS[int(time.time() // 300) % len(TEMAS_ALIEXPRESS)]
    ofertas = []
    for p in buscar_aliexpress(tema):
        try:
            desconto = int(float(str(p.get("discount", "0")).rstrip("%") or 0))
            nota = float(str(p.get("evaluate_rate", "0")).rstrip("%") or 0)
            venda = float(p.get("target_sale_price") or 0)
            original = float(p.get("target_original_price") or 0)
            app = float(p.get("target_app_sale_price") or 0)
        except (TypeError, ValueError):
            continue
        # Só preços em reais (a API às vezes devolve outra moeda)
        moeda = (p.get("target_sale_price_currency") or "BRL").upper()
        if moeda != "BRL" or venda <= 0:
            continue
        # Desconto conferido pelos próprios preços, não só pelo campo "discount"
        if original > venda:
            desconto = max(desconto, round(100 - venda / original * 100))
        if desconto < config.ALI_DESCONTO_MIN or (nota and nota < 92):
            continue
        if venda < config.PRECO_MIN or int(p.get("lastest_volume") or 0) < config.ALI_VENDAS_MIN:
            continue
        if not p.get("promotion_link") or not p.get("product_title"):
            continue
        # Cupom do vendedor/plataforma, quando a API informa
        cupom, cupom_texto, preco_cupom = "", "", ""
        info = p.get("promo_code_info") or {}
        if isinstance(info, dict) and info.get("promo_code"):
            cupom = str(info["promo_code"]).upper()
            cupom_texto, preco_cupom = _calcular_cupom(info, venda)
        ofertas.append(Oferta(
            id=f"ali:{p.get('product_id')}",
            titulo=p["product_title"],
            link=p.get("product_detail_url", ""),
            preco=_reais(venda),
            preco_antigo=_reais(original) if original > venda else "",
            imagem=p.get("product_main_image_url", ""),
            cupom=cupom,
            loja="AliExpress",
            link_afiliado=p["promotion_link"],
            chave=f"AliExpress:{p.get('product_id')}",
            preco_app=_reais(app) if 0 < app < venda else "",
            cupom_texto=cupom_texto,
            preco_cupom=preco_cupom,
            desconto=desconto,
            vendas=int(p.get("lastest_volume") or 0),
        ))
    # Prioridade: maior desconto primeiro, depois os mais vendidos
    ofertas.sort(key=lambda o: (o.desconto, o.vendas), reverse=True)
    log.info("%d ofertas boas na busca do AliExpress (tema: %s)", len(ofertas), tema)
    return ofertas


def coletar():
    CUPONS_VISTOS.clear()
    todas = []
    for canal in config.CANAIS_FONTE:
        todas.extend(ler_canal(canal))
    for url in config.FEEDS:
        todas.extend(ler_feed(url))
    todas.extend(ofertas_aliexpress())
    return todas
