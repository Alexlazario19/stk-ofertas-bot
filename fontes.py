"""Lê os feeds RSS e transforma cada item em uma Oferta."""
import calendar
import html
import logging
import re
import time
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

import feedparser
import requests

import config
import cupons

# (Cupom, canal, loja) vistos nesta rodada; o bot guarda no banco
CUPONS_VISTOS = []

log = logging.getLogger("fontes")

# Ignora ofertas mais velhas que isso (provavelmente já acabaram)
IDADE_MAXIMA_HORAS = 6

_NUMERO_BRL = r"(?:\d{1,3}(?:\.\d{3})+|\d{1,6})(?:,\d{2})?"
_PRECO = re.compile(r"R\$\s?" + _NUMERO_BRL)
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
    cupom_instrucao: str = ""  # combinação de cupons indicada na oferta
    tributos_inclusos: bool = False  # só True quando a fonte declara isso explicitamente
    preco_historico: str = ""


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
        r = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=(4, 12))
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
_PRECO_POR = re.compile(r"por\s*:?\s*(?:apenas\s*)?(R\$\s?" + _NUMERO_BRL + r")", re.I)
# Preço antigo: "De R$ 200" ou "R$ 1.049 por R$ 879"
_PRECO_DE = re.compile(
    r"\bde\s*:?\s*(R\$\s?" + _NUMERO_BRL + r")"
    r"|(R\$\s?" + _NUMERO_BRL + r")\s*por\b",
    re.I,
)
# Código de cupom em MAIÚSCULAS logo depois da palavra "cupom" (ex: "Cupom: NERD10")
_CUPOM = re.compile(r"(?i:cupo[mn])\s*:?\s*([A-Z0-9][A-Z0-9_-]{3,19})\b")
# Preço no Pix: "R$ 399,90 no Pix" / "Pix: R$ 399,90" / "à vista no Pix R$ 399"
_PRECO_PIX = re.compile(
    r"(?:(?:no|via|pelo)\s+pix\s*:?\s*(R\$\s?" + _NUMERO_BRL + r"))"
    r"|(?:(R\$\s?" + _NUMERO_BRL + r")\s*(?:no|via|pelo|à vista.{0,10})\s*pix)"
    r"|(?:pix\s*:?\s*(R\$\s?" + _NUMERO_BRL + r"))",
    re.I,
)
# Percentual à vista no Pix: "5% off à vista no Pix". Quando o anúncio não
# informa o valor final, ele pode ser calculado a partir do preço principal.
_DESCONTO_PIX = re.compile(
    r"(\d{1,2})\s*%\s*(?:off|de\s+desconto)\s*"
    r"(?:à\s+vista\s*)?(?:no|via|pelo)\s+pix\b",
    re.I,
)
# Parcelamento: "12x R$ 49,99 sem juros" / "em até 10x de R$ 59,99"
_PARCELAS = re.compile(
    r"(\d{1,2})x\s*(?:de\s*)?(R\$\s?" + _NUMERO_BRL + r")\s*(sem juros)?",
    re.I,
)
_PARCELAS_DO_TOTAL = re.compile(
    r"R\$\s?(" + _NUMERO_BRL + r")\s+em\s+(?:até\s+)?(\d{1,2})x\s*(sem juros)?",
    re.I,
)
_TOTAL_PARCELADO = re.compile(
    r"total\s+(?:parcelado|do\s+parcelamento)\s*:?"
    r"\s*(R\$\s?" + _NUMERO_BRL + r")",
    re.I,
)


def _linhas(html_msg):
    texto = re.sub(r"<br\s*/?>", "\n", html_msg)
    texto = html.unescape(_TAGS.sub("", texto))
    return [l.strip() for l in texto.splitlines() if l.strip()]


def _imagem_canal(bloco):
    """Extrai a foto anexada ao post no Telegram (a imagem fica fora do texto)."""
    foto = re.search(
        r'<a\b[^>]*class="[^"]*\btgme_widget_message_photo_wrap\b[^"]*"[^>]*>',
        bloco, re.I,
    )
    if not foto:
        return ""
    fundo = re.search(r"""background-image\s*:\s*url\(\s*['"]?([^'")]+)""", foto.group(0), re.I)
    return html.unescape(fundo.group(1)) if fundo else ""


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
    from lojas import SHOPEE, identificar_loja, limpar_url

    externos = [
        html.unescape(h) for h in hrefs
        if h.startswith("http") and "t.me/" not in h and "telegram." not in h
    ]
    reconhecidos = [(identificar_loja(h), h) for h in externos]
    primeiro = next(((loja, h) for loja, h in reconhecidos if loja), None)
    if primeiro and primeiro[0] == SHOPEE:
        shopee_links = [h for loja, h in reconhecidos if loja == SHOPEE]
        # Posts como os do Peperaio incluem antes o link de uma campanha;
        # o link do produto normalmente vem em seguida.
        produto_direto = next((h for h in reversed(shopee_links)
                               if limpar_url(SHOPEE, h)), None)
        return produto_direto or shopee_links[-1]
    return primeiro[1] if primeiro else (externos[0] if externos else "")


def _antigo(achado, preco):
    if not achado:
        return ""
    valor = achado.group(1) or achado.group(2)
    return valor if valor != preco else ""


def ler_canal(canal):
    canal = canal.strip().lstrip("@").replace("https://t.me/", "").strip("/")
    url = f"https://t.me/s/{canal}"
    try:
        r = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=(4, 12))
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
        # Nunca inferimos tributos pelo valor: só usamos a afirmação explícita
        # publicada pela fonte (ex.: "tributos já incluídos").
        tributos_inclusos = bool(re.search(
            r"(?:tributos?|impostos?)\s+(?:já\s+)?(?:inclu[ií]dos?|inclusos?)|"
            r"valor\s+(?:já\s+)?com\s+(?:os\s+)?(?:tributos?|impostos?)",
            texto, re.I,
        ))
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
        total_parcelado = _TOTAL_PARCELADO.search(texto)
        excluir = set()
        if parc_match:
            excluir.add(parc_match.group(2))
        if pix_match:
            excluir.add(pix_match.group(1) or pix_match.group(2) or pix_match.group(3) or "")
        if total_parcelado:
            excluir.add(total_parcelado.group(1))
        excluir.discard("")
        precos_reais = [p for p in todos_precos if p not in excluir]
        if not precos_reais and pix_match:
            # Se o anúncio informa somente o preço Pix, use-o como preço-base
            # em vez de confundi-lo com o valor de cada parcela.
            pix_expresso = pix_match.group(1) or pix_match.group(2) or pix_match.group(3)
            if pix_expresso:
                precos_reais = [pix_expresso]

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
        # O "de R$ ..." de "12x de R$ ..." é valor de parcela, não preço antigo.
        if parc_match and preco_antigo == parc_match.group(2):
            preco_antigo = ""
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
        elif preco:
            desconto_pix = _DESCONTO_PIX.search(texto)
            if desconto_pix:
                valor_pix = (
                    Decimal(str(_valor_preco(preco)))
                    * (Decimal(100 - int(desconto_pix.group(1))) / Decimal(100))
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                reais, centavos = f"{valor_pix:,.2f}".split(".")
                preco_pix = f"R$ {reais.replace(',', '.')},{centavos}"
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
        else:
            parc_total = _PARCELAS_DO_TOTAL.search(texto)
            if parc_total:
                qtd = int(parc_total.group(2))
                valor_parcela = (
                    Decimal(str(_valor_preco(parc_total.group(1)))) / Decimal(qtd)
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                reais, centavos = f"{valor_parcela:,.2f}".split(".")
                sem_juros = " sem juros" if parc_total.group(3) else ""
                parcelas = f"{qtd}x R$ {reais.replace(',', '.')},{centavos}{sem_juros}"
        ofertas.append(
            Oferta(
                id=f"tg:{m.group(1)}",
                titulo=titulo,
                link=link,
                preco=preco,
                imagem=_imagem_canal(bloco),
                preco_antigo=preco_antigo,
                cupom=cupom.group(1).upper() if cupom
                else ("*" if re.search(r"com\s+cupo|aplique o cupo|ative o cupo", texto, re.I) else ""),
                moedas=cupons.moedas(texto),
                preco_pix=preco_pix,
                parcelas=parcelas,
                cupom_instrucao=cupons.instrucao(texto),
                tributos_inclusos=tributos_inclusos,
            )
        )
    ofertas.reverse()  # mais novas primeiro
    log.info("%d ofertas recentes em uma das fontes", len(ofertas))
    return ofertas


# ----------------------------------------------------------------------------
# Busca própria no AliExpress (produtos em alta, já com link de afiliado)
# ----------------------------------------------------------------------------
TEMAS_ALIEXPRESS = [
    "PC gamer e acessórios", "placa de vídeo para PC", "processador AMD Ryzen",
    "memória RAM DDR5", "SSD NVMe para PC", "monitor gamer",
    "teclado mecânico gamer", "mouse gamer", "headset gamer para PC",
    "cadeira gamer e ergonômica", "acessórios para setup gamer",
    "microfone e webcam para streaming", "acessórios para PS5 e Xbox",
    "automação residencial com Alexa", "dispositivos inteligentes Wi-Fi Alexa",
    "roteador Wi-Fi 6 e acessórios de rede",
]

TEMAS_SHOPEE = [
    "ssd nvme", "memoria ram", "processador ryzen", "placa de video",
    "monitor gamer", "teclado mecanico gamer", "mouse gamer", "headset gamer",
    "air cooler", "water cooler", "gabinete gamer", "notebook gamer",
    "cadeira gamer", "microfone para streaming", "webcam", "automacao alexa",
    "roteador wifi",
]


def _preco_shopee(valor):
    texto = re.sub(r"[^0-9,.]", "", str(valor or "")).strip()
    if not texto:
        return 0.0
    if "," in texto and "." in texto:
        texto = texto.replace(".", "").replace(",", ".")
    else:
        texto = texto.replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return 0.0


def ofertas_shopee(banco=None):
    """Busca produtos afiliados da Shopee; só publica quedas confirmadas no histórico."""
    import lojas
    import descricoes

    if not config.SHOPEE_BUSCA:
        return []
    quantidade = max(1, min(config.SHOPEE_BUSCAS_POR_RODADA, len(TEMAS_SHOPEE)))
    rodada = int(time.time() // 300)
    inicio = (rodada * quantidade) % len(TEMAS_SHOPEE)
    temas = [TEMAS_SHOPEE[(inicio + i) % len(TEMAS_SHOPEE)]
             for i in range(quantidade)]
    produtos = {}
    for tema in temas:
        stop = {"para", "com", "de", "do", "da", "e", "em", "no", "na", "por"}
        essenciais = [t for t in re.findall(r"[\wÀ-ÿ]+", tema.lower()) if t not in stop]
        termos = [tema, " ".join(essenciais[:2])]
        if essenciais:
            termos.append(essenciais[0])
        resultados = []
        consultados = set()
        for termo in termos:
            if not termo or termo.casefold() in consultados:
                continue
            consultados.add(termo.casefold())
            resultados = lojas.buscar_shopee(termo, 10)
            if resultados:
                break
        for produto in resultados:
            produto_id = str(produto.get("itemId") or "").strip()
            if produto_id:
                produtos.setdefault(produto_id, produto)
    ofertas = []
    for p in produtos.values():
        titulo = str(p.get("productName") or "").strip()
        produto_id = str(p.get("itemId") or "").strip()
        preco = _preco_shopee(p.get("price"))
        try:
            desconto_api = int(p.get("priceDiscountRate") or 0)
            nota = float(p.get("ratingStar") or 0)
        except (TypeError, ValueError):
            continue
        if (not produto_id or not titulo or preco < config.PRECO_MIN
                or desconto_api < 15 or nota < 4.5
                or not descricoes.eh_eletronico(titulo)):
            continue
        historico = banco.registrar_preco_shopee(
            produto_id, preco, config.SHOPEE_DESCONTO_MIN
        ) if banco else None
        if not (historico and historico.get("bom")
                and historico.get("desconto", 0) >= config.SHOPEE_DESCONTO_MIN):
            continue
        link = p.get("productLink") or ""
        afiliado = p.get("offerLink") or ""
        if not link or not afiliado:
            continue
        ofertas.append(Oferta(
            id=f"shopee:{produto_id}",
            titulo=titulo,
            link=link,
            preco=_reais(preco),
            imagem=p.get("imageUrl") or "",
            loja="Shopee",
            link_afiliado=afiliado,
            chave=f"Shopee:{produto_id}",
            desconto=historico["desconto"],
            preco_historico=f"{historico['desconto']}% {historico['descricao']}",
        ))
    ofertas.sort(key=lambda o: o.desconto, reverse=True)
    log.info("%d ofertas Shopee confirmadas no histórico (temas: %s)",
             len(ofertas), ", ".join(temas))
    return ofertas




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


def ofertas_aliexpress(banco=None):
    from lojas import buscar_aliexpress

    if not config.ALI_BUSCA:
        return []
    # Pesquisa dois temas por rodada; assim aumenta a cobertura e o histórico
    # dos produtos sem depender de repetir uma consulta por muitas horas.
    quantidade_temas = max(1, min(config.ALI_BUSCAS_POR_RODADA, len(TEMAS_ALIEXPRESS)))
    rodada = int(time.time() // 600)
    inicio = (rodada * quantidade_temas) % len(TEMAS_ALIEXPRESS)
    temas = [TEMAS_ALIEXPRESS[(inicio + i) % len(TEMAS_ALIEXPRESS)]
             for i in range(quantidade_temas)]
    produtos = {}
    for tema in temas:
        for produto in buscar_aliexpress(tema):
            produto_id = str(produto.get("product_id") or "").strip()
            if produto_id:
                produtos.setdefault(produto_id, produto)
    ofertas = []
    sem_historico_ou_cupom = 0
    for p in produtos.values():
        try:
            nota = float(str(p.get("evaluate_rate", "0")).rstrip("%") or 0)
            venda = float(p.get("target_sale_price") or 0)
            app = float(p.get("target_app_sale_price") or 0)
        except (TypeError, ValueError):
            continue
        # Só preços em reais (a API às vezes devolve outra moeda)
        moeda = (p.get("target_sale_price_currency") or "BRL").upper()
        if moeda != "BRL" or venda <= 0:
            continue
        historico = banco.registrar_preco_ali(p.get("product_id"), venda) if banco else None
        # Um cupom válido informado pela API pode comprovar economia antes de
        # o histórico próprio do produto ter amostras suficientes.
        cupom, cupom_texto, preco_cupom = "", "", ""
        info = p.get("promo_code_info") or {}
        if isinstance(info, dict) and info.get("promo_code"):
            cupom = str(info["promo_code"]).upper()
            cupom_texto, preco_cupom = _calcular_cupom(info, venda)
        final_cupom, final_em_reais = _numero_brl(preco_cupom)
        desconto_cupom = ((1 - final_cupom / venda) * 100
                          if final_em_reais and 0 < final_cupom < venda else 0)
        cupom_forte = desconto_cupom >= config.ALI_DESCONTO_MIN
        historico_bom = bool(historico and historico["bom"]
                             and historico["desconto"] >= config.ALI_DESCONTO_MIN)
        if not historico_bom and not cupom_forte:
            sem_historico_ou_cupom += 1
            continue
        # Só mostra o desconto histórico quando o próprio bot mediu a queda.
        desconto = historico["desconto"] if historico_bom else 0
        if nota < 85:
            continue
        try:
            vendas = int(re.sub(r"\D", "", str(p.get("lastest_volume") or "0")) or 0)
        except (TypeError, ValueError):
            vendas = 0
        if venda < config.PRECO_MIN or vendas < config.ALI_VENDAS_MIN:
            continue
        if not p.get("promotion_link") or not p.get("product_title"):
            continue
        ofertas.append(Oferta(
            id=f"ali:{p.get('product_id')}",
            titulo=p["product_title"],
            link=p.get("product_detail_url", ""),
            preco=_reais(venda),
            preco_antigo="",
            imagem=p.get("product_main_image_url", ""),
            cupom=cupom,
            loja="AliExpress",
            link_afiliado=p["promotion_link"],
            chave=f"AliExpress:{p.get('product_id')}",
            preco_app=_reais(app) if 0 < app < venda else "",
            cupom_texto=cupom_texto,
            preco_cupom=preco_cupom,
            desconto=desconto,
            vendas=vendas,
            preco_historico=(f"{desconto}% {historico['descricao']}" if historico_bom else ""),
        ))
    ofertas.sort(key=lambda o: (o.vendas, o.desconto), reverse=True)
    log.info("%d ofertas confirmadas no AliExpress (temas: %s; %d aguardando histórico ou cupom elegível)",
             len(ofertas), ", ".join(temas), sem_historico_ou_cupom)
    return ofertas


def coletar(banco=None):
    CUPONS_VISTOS.clear()
    todas = []
    for canal in config.CANAIS_FONTE:
        todas.extend(ler_canal(canal))
    for url in config.FEEDS:
        todas.extend(ler_feed(url))
    todas.extend(ofertas_aliexpress(banco))
    todas.extend(ofertas_shopee(banco))
    return todas

