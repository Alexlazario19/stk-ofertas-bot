"""Descobre de qual loja é cada link e gera o link de afiliado.

Amazon, Shopee e AliExpress são resolvidas aqui.
O Mercado Livre fica em mercadolivre.py, porque precisa do navegador.
"""
import hashlib
from html import unescape as _html_unescape
import hmac
import json
import logging
import re
import time
from urllib.parse import urlparse

import requests

import config

log = logging.getLogger("lojas")

AMAZON = "Amazon"
SHOPEE = "Shopee"
ALIEXPRESS = "AliExpress"
MERCADO_LIVRE = "Mercado Livre"

_DOMINIOS = [
    (AMAZON, ("amazon.com.br", "amzn.to", "amzn.com", "link.amazon", "a.co")),
    (SHOPEE, ("shopee.com.br", "shope.ee", "shp.ee")),
    (ALIEXPRESS, ("aliexpress.com", "aliexpress.us", "a.co.aliexpress", "s.click.aliexpress.com")),
    (MERCADO_LIVRE, ("mercadolivre.com.br", "mercadolivre.com", "mercadolibre.com", "meli.la")),
]

_LINK_DE_LOJA = re.compile(
    r"https?://[^\s\"'<>]*(?:amazon\.com\.br|amzn\.to|link\.amazon|shopee\.com\.br|shope\.ee|"
    r"aliexpress\.com|mercadolivre\.com(?:\.br)?|meli\.la)[^\s\"'<>]*",
    re.I,
)

_sessao = requests.Session()
_sessao.headers.update({"User-Agent": config.USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9"})


# ----------------------------------------------------------------------------
# Identificação e limpeza de links
# ----------------------------------------------------------------------------
def identificar_loja(url):
    host = (urlparse(url).hostname or "").lower()
    for loja, dominios in _DOMINIOS:
        if any(host == d or host.endswith("." + d) for d in dominios):
            return loja
    return None


def resolver_url(url, max_saltos=3):
    """Segue redirecionamentos (encurtadores, links de sites de promoção)
    até chegar na página da loja."""
    atual = url
    for _ in range(max_saltos):
        try:
            r = _sessao.get(atual, timeout=(3, 8), allow_redirects=True)
        except requests.RequestException as e:
            log.warning("Não consegui abrir %s: %s", atual, e)
            return atual
        final = r.url
        if identificar_loja(final):
            return final
        # Alguns sites redirecionam via JavaScript: procura o link da loja no HTML
        achado = _LINK_DE_LOJA.search(r.text[:300_000])
        if not achado:
            return final
        atual = achado.group(0).replace("\\/", "/").replace("&amp;", "&")
    return atual


def limpar_url(loja, url):
    """Remove rastreamentos de terceiros e deixa só o endereço do produto.
    Retorna None se o link não for de um produto."""
    p = urlparse(url)
    if loja == AMAZON:
        m = re.search(r"/(?:dp|gp/product|gp/aw/d)/([A-Z0-9]{10})", p.path, re.I)
        return f"https://www.amazon.com.br/dp/{m.group(1).upper()}" if m else None
    if loja == SHOPEE:
        opaanlp = re.search(r"/opaanlp/(\d+)/(\d+)", p.path, re.I)
        if opaanlp:
            return f"https://shopee.com.br/product/{opaanlp.group(1)}/{opaanlp.group(2)}"
        if not re.search(r"(-i\.\d+\.\d+|/product/\d+/\d+)", p.path):
            return None
        return f"https://shopee.com.br{p.path}"
    if loja == ALIEXPRESS:
        m = re.search(r"/item/(\d+)\.html", p.path)
        return f"https://pt.aliexpress.com/item/{m.group(1)}.html" if m else None
    if loja == MERCADO_LIVRE:
        if not re.search(r"MLB-?\d+", p.path, re.I):
            return None
        return f"{p.scheme}://{p.hostname}{p.path}"
    return url


def chave_produto(loja, url_limpa):
    """Identificador estável do produto, para não postar o mesmo duas vezes."""
    padroes = {
        AMAZON: r"/dp/([A-Z0-9]{10})",
        SHOPEE: r"(?:i\.|product/)(\d+)[./](\d+)",
        ALIEXPRESS: r"/item/(\d+)",
        MERCADO_LIVRE: r"(MLB-?\d+)",
    }
    m = re.search(padroes.get(loja, r"$^"), url_limpa, re.I)
    ident = "-".join(m.groups()) if m else url_limpa
    return f"{loja}:{ident.upper().replace('-', '')}"


def resolver_produto(url):
    """Segue o link até a página da loja. Se for um encurtador (amzn.to,
    link.amazon, meli.la...), segue até a página do produto de verdade."""
    loja = identificar_loja(url)
    if loja and limpar_url(loja, url):
        return url
    return resolver_url(url)


# ----------------------------------------------------------------------------
# Dados do produto direto da loja (título e foto próprios, não do canal de origem)
# ----------------------------------------------------------------------------
_OG_IMAGE = re.compile(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', re.I)
_AMZ_TITULO = re.compile(r'<span[^>]+id="productTitle"[^>]*>(.*?)</span>', re.S)
_AMZ_IMAGEM = re.compile(r'data-old-hires="(https://[^"]+)"|"hiRes":"(https://[^"]+)"')


def dados_produto(loja, url_limpa):
    """Tenta pegar título e foto na página da loja. Retorna ("", "") se a loja
    bloquear (é normal a Amazon pedir captcha para servidores)."""
    if loja != AMAZON:
        return "", ""
    try:
        r = _sessao.get(url_limpa, timeout=(3, 8))
    except requests.RequestException:
        return "", ""
    if r.status_code != 200 or "captcha" in r.text[:20000].lower():
        return "", ""
    titulo = _AMZ_TITULO.search(r.text)
    titulo = re.sub(r"\s+", " ", titulo.group(1)).strip() if titulo else ""
    imagem = _AMZ_IMAGEM.search(r.text) or _OG_IMAGE.search(r.text)
    imagem = next((g for g in imagem.groups() if g), "") if imagem else ""
    import html as _html
    return _html.unescape(titulo), imagem


def _baixar_imagem(url):
    if not url:
        return None
    try:
        r = _sessao.get(url, timeout=(3, 8))
    except requests.RequestException:
        return None
    if r.status_code == 200 and r.headers.get("content-type", "").lower().startswith("image/") and len(r.content) > 2000:
        return r.content
    return None


def _foto_open_graph(url):
    try:
        r = _sessao.get(url, timeout=(4, 8))
    except requests.RequestException:
        return None
    if r.status_code != 200 or "captcha" in r.text[:20000].lower():
        return None
    for tag in re.findall(r"<meta\\b[^>]*>", r.text[:500000], re.I):
        if not re.search(r"(?:property|name)\\s*=\\s*['\\\"]og:image(?:\\:secure_url)?['\\\"]", tag, re.I):
            continue
        m = re.search(r"content\\s*=\\s*['\\\"]([^'\\\"]+)", tag, re.I)
        if m:
            foto = _baixar_imagem(_html_unescape(m.group(1)))
            if foto:
                return foto
    return None


def foto_produto(loja, url_limpa):
    """Baixa uma foto do anúncio para publicar sem a prévia automática do link."""
    if loja == AMAZON:
        m = re.search(r"/dp/([A-Z0-9]{10})", url_limpa)
        if m:
            asin = m.group(1)
            candidatas = [
                f"https://m.media-amazon.com/images/P/{asin}.01._SCLZZZZZZZ_SL1000_.jpg",
                f"https://m.media-amazon.com/images/P/{asin}.01._SCLZZZZZZZ_.jpg",
                f"https://images-na.ssl-images-amazon.com/images/P/{asin}.01.LZZZZZZZ.jpg",
            ]
            for imagem_url in candidatas:
                foto = _baixar_imagem(imagem_url)
                if foto:
                    return foto
    elif loja == ALIEXPRESS:
        m = re.search(r"/item/(\d+)\.html", url_limpa)
        if m:
            produto = chamar_ali(
                "aliexpress.affiliate.productdetail.get",
                {"product_ids": m.group(1), "fields": "product_main_image_url",
                 "target_currency": "BRL", "target_language": "PT", "country": "BR"},
            )
            try:
                produtos = produto["products"]["product"] or []
            except (KeyError, TypeError):
                produtos = []
            for item in produtos:
                foto = _baixar_imagem(item.get("product_main_image_url", ""))
                if foto:
                    return foto
    return _foto_open_graph(url_limpa)
# ----------------------------------------------------------------------------
# Amazon: basta acrescentar a tag
# ----------------------------------------------------------------------------
def link_amazon(url_limpa):
    if not config.AMAZON_TAG:
        return None
    return f"{url_limpa}?tag={config.AMAZON_TAG}"


def link_prime(banco=None):
    """Link de afiliado do teste grátis de 30 dias do Prime (encurtado e guardado)."""
    if not config.AMAZON_TAG:
        return ""
    if banco:
        salvo = banco.ler_estado("prime_link")
        if salvo:
            return salvo
    longo = f"https://www.amazon.com.br/amazonprime?tag={config.AMAZON_TAG}"
    curto = encurtar(longo, "prime") or longo
    if banco and curto != longo:
        banco.gravar_estado("prime_link", curto)
    return curto


# ----------------------------------------------------------------------------
# Shopee: Open API oficial (GraphQL + assinatura SHA256)
# ----------------------------------------------------------------------------
SHOPEE_ENDPOINT = "https://open-api.affiliate.shopee.com.br/graphql"


def assinatura_shopee(app_id, timestamp, payload, secret):
    return hashlib.sha256(f"{app_id}{timestamp}{payload}{secret}".encode()).hexdigest()


def link_shopee(url_limpa):
    if not (config.SHOPEE_APP_ID and config.SHOPEE_SECRET):
        return None
    consulta = (
        "mutation{generateShortLink(input:{originUrl:%s,subIds:[\"telegram\"]}){shortLink}}"
        % json.dumps(url_limpa)
    )
    payload = json.dumps({"query": consulta}, separators=(",", ":"))
    ts = int(time.time())
    assinatura = assinatura_shopee(config.SHOPEE_APP_ID, ts, payload, config.SHOPEE_SECRET)
    cabecalho = {
        "Content-Type": "application/json",
        "Authorization": f"SHA256 Credential={config.SHOPEE_APP_ID}, "
        f"Timestamp={ts}, Signature={assinatura}",
    }
    try:
        r = requests.post(SHOPEE_ENDPOINT, data=payload, headers=cabecalho, timeout=20)
        dados = r.json()
    except (requests.RequestException, ValueError) as e:
        log.error("Shopee: falha na requisição: %s", e)
        return None
    if dados.get("errors"):
        log.error("Shopee recusou: %s", dados["errors"])
        return None
    return ((dados.get("data") or {}).get("generateShortLink") or {}).get("shortLink")


def buscar_shopee(keyword, quantidade=10):
    """Pesquisa ofertas de produtos na API de afiliados da Shopee."""
    if not (config.SHOPEE_APP_ID and config.SHOPEE_SECRET):
        return []
    consulta = (
        "{ productOfferV2(keyword:" + json.dumps(keyword, ensure_ascii=True)
        + ", listType:2, sortType:1, page:1, limit:" + str(max(1, min(50, int(quantidade))))
        + ") { nodes { itemId productName price priceMin priceMax priceDiscountRate "
          "sales ratingStar imageUrl productLink offerLink shopName } } }"
    )
    payload = json.dumps({"query": consulta}, separators=(",", ":"))
    ts = int(time.time())
    assinatura = assinatura_shopee(config.SHOPEE_APP_ID, ts, payload, config.SHOPEE_SECRET)
    cabecalho = {
        "Content-Type": "application/json",
        "Authorization": f"SHA256 Credential={config.SHOPEE_APP_ID}, "
        f"Timestamp={ts}, Signature={assinatura}",
    }
    try:
        r = requests.post(SHOPEE_ENDPOINT, data=payload, headers=cabecalho, timeout=25)
        dados = r.json()
    except (requests.RequestException, ValueError) as e:
        log.warning("Shopee: busca indisponível (%s)", type(e).__name__)
        return []
    if dados.get("errors"):
        log.warning("Shopee: consulta de produtos recusada: %s",
                    str(dados["errors"][0].get("message", ""))[:160])
        return []
    resultado = (dados.get("data") or {}).get("productOfferV2") or {}
    return resultado.get("nodes") or []


# ----------------------------------------------------------------------------
# AliExpress: aliexpress.affiliate.link.generate (assinatura HMAC-SHA256)
# ----------------------------------------------------------------------------
ALI_ENDPOINT = "https://api-sg.aliexpress.com/sync"


def assinatura_ali(parametros, secret):
    texto = "".join(f"{k}{parametros[k]}" for k in sorted(parametros))
    return hmac.new(secret.encode(), texto.encode(), hashlib.sha256).hexdigest().upper()


# ----------------------------------------------------------------------------
# Encurtador de links (is.gd, com TinyURL de reserva)
# ----------------------------------------------------------------------------
_encurtados = {}
_falhas_encurtadores = {}


def encurtar(link, loja=""):
    """Devolve o link encurtado (com o nome da loja no endereço, quando dá)
    ou None se nenhum encurtador responder.
    Ex: https://is.gd/abc123"""
    if link in _encurtados:
        return _encurtados[link]
    tentativas = [
        ("https://is.gd/create.php", {"format": "simple", "url": link}),
        ("https://tinyurl.com/api-create.php", {"url": link}),
    ]
    for endereco, params in tentativas:
        provedor = endereco.split("/")[2]
        if time.time() < _falhas_encurtadores.get(provedor, 0):
            continue
        try:
            r = requests.get(endereco, params=params, timeout=(3, 5))
        except requests.RequestException as e:
            _falhas_encurtadores[provedor] = time.time() + 15 * 60
            log.warning("Encurtador %s indisponível; vou tentar novamente mais tarde (%s)",
                        provedor, type(e).__name__)
            continue
        curto = r.text.strip()
        if r.status_code == 200 and curto.startswith("https://") and len(curto) < 70:
            _encurtados[link] = curto
            return curto
        _falhas_encurtadores[provedor] = time.time() + 15 * 60
        log.warning("Encurtador %s recusou o pedido; vou tentar novamente mais tarde", provedor)
    return None


def chamar_ali(metodo, extra):
    """Chama a API de afiliados do AliExpress e devolve o 'resp_result' ou None."""
    if not (config.ALI_APP_KEY and config.ALI_APP_SECRET and config.ALI_TRACKING_ID):
        return None
    params = {
        "app_key": config.ALI_APP_KEY,
        "method": metodo,
        "timestamp": str(int(time.time() * 1000)),
        "sign_method": "sha256",
        "tracking_id": config.ALI_TRACKING_ID,
        **extra,
    }
    params["sign"] = assinatura_ali(params, config.ALI_APP_SECRET)
    try:
        r = requests.post(ALI_ENDPOINT, data=params, timeout=25)
        dados = r.json()
    except (requests.RequestException, ValueError) as e:
        log.error("AliExpress: falha na requisição: %s", e)
        return None
    chave = metodo.replace(".", "_") + "_response"
    falha = dados.get("error_response", {})
    if falha.get("code") == "InsufficientPermission":
        log.warning("AliExpress: app sem permissão para %s; ignorando esse método", metodo)
        return None
    resultado_vazio = (dados.get(chave, {}).get("resp_result", {})
                       if isinstance(dados.get(chave), dict) else {})
    if resultado_vazio.get("resp_code") == 405 and resultado_vazio.get("resp_msg") == "The result is empty":
        log.debug("AliExpress: busca sem resultados para %s", metodo)
        return None
    try:
        return dados[chave]["resp_result"]["result"]
    except (KeyError, TypeError):
        log.error("AliExpress recusou (%s): %s", metodo, str(dados)[:400])
        return None


def link_aliexpress(url_limpa):
    """Link de afiliado curto oficial (s.click.aliexpress.com/e/_xxx)."""
    resultado = chamar_ali("aliexpress.affiliate.link.generate",
                           {"promotion_link_type": "0", "source_values": url_limpa})
    try:
        links = resultado["promotion_links"]["promotion_link"]
        link = links[0]["promotion_link"]
    except (KeyError, IndexError, TypeError):
        log.warning("AliExpress não gerou link curto para %s: %s", url_limpa, str(resultado)[:200])
        return None
    return link


def campanhas_aliexpress():
    """Nomes das campanhas em destaque do AliExpress (se a conta tiver acesso)."""
    resultado = chamar_ali("aliexpress.affiliate.featuredpromo.get", {"fields": "promo_name,promo_desc"})
    try:
        promos = resultado["promos"]["promo"] or []
    except (KeyError, TypeError):
        return []
    return [p.get("promo_name", "").strip() for p in promos if p.get("promo_name")][:4]


def buscar_aliexpress(palavra, quantidade=30):
    """Busca produtos brasileiros; tenta uma consulta mais ampla se a específica vier vazia."""
    parametros = {
        "keywords": palavra,
        "page_no": "1",
        "page_size": str(quantidade),
        "sort": "LAST_VOLUME_DESC",
        "target_currency": "BRL",
        "target_language": "PT",
        "ship_to_country": "BR",
    }
    termos = [palavra]
    essenciais = [t for t in re.findall(r"[\wÀ-ÿ]+", palavra.lower())
                  if t not in {"para", "com", "de", "do", "da", "e", "em", "no", "na", "por"}]
    amplo = " ".join(essenciais[:2])
    if amplo and amplo.casefold() != palavra.casefold():
        termos.append(amplo)
    for termo in termos:
        consulta = {**parametros, "keywords": termo}
        resultado = chamar_ali("aliexpress.affiliate.product.query", consulta)
        try:
            produtos = resultado["products"]["product"] or []
        except (KeyError, TypeError):
            produtos = []
        if produtos:
            if termo != palavra:
                log.info("AliExpress: busca ampliada de '%s' para '%s'", palavra, termo)
            return produtos
    return []


GERADORES = {AMAZON: link_amazon, SHOPEE: link_shopee, ALIEXPRESS: link_aliexpress}


def loja_configurada(loja):
    if loja == AMAZON:
        return bool(config.AMAZON_TAG)
    if loja == SHOPEE:
        return bool(config.SHOPEE_APP_ID and config.SHOPEE_SECRET)
    if loja == ALIEXPRESS:
        return bool(config.ALI_APP_KEY and config.ALI_APP_SECRET and config.ALI_TRACKING_ID)
    if loja == MERCADO_LIVRE:
        return config.ML_ATIVO and config.ML_SESSAO.exists()
    return False

