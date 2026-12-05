"""Descobre de qual loja é cada link e gera o link de afiliado.

Amazon, Shopee e AliExpress são resolvidas aqui.
O Mercado Livre fica em mercadolivre.py, porque precisa do navegador.
"""
import hashlib
import html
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
    até chegar na página do produto. Links do ML podem parar primeiro em
    /sec/<codigo>; nesse caso, procura a URL canônica do anúncio na página."""
    atual = url
    for _ in range(max_saltos):
        try:
            r = _sessao.get(atual, timeout=(3, 8), allow_redirects=True)
        except requests.RequestException as e:
            log.warning("Não consegui abrir %s: %s", atual, e)
            return atual
        final = r.url
        loja_final = identificar_loja(final)
        if loja_final and limpar_url(loja_final, final):
            return final
        # O encurtador do ML pode terminar num link de afiliado /sec/<código>,
        # que não contém o MLB. Procura o endereço canônico do anúncio no HTML
        # antes de desistir, sem escolher links de outros produtos da página.
        corpo = html.unescape(r.text[:300_000]).replace("\\/", "/")
        if loja_final == MERCADO_LIVRE:
            tags_canonicas = re.findall(
                r'<(?:link|meta)\b[^>]*(?:rel=["\']canonical["\']|'
                r'(?:property|name)=["\']og:url["\'])[^>]*>',
                corpo, re.I,
            )
            for tag in tags_canonicas:
                candidato = re.search(r'(?:href|content)=["\']([^"\']+)', tag, re.I)
                if candidato:
                    url_canonica = candidato.group(1).replace("&amp;", "&")
                    if limpar_url(MERCADO_LIVRE, url_canonica):
                        return url_canonica
            # Algumas páginas não têm canonical, mas incluem o link do anúncio
            # no estado inicial da aplicação. Só aceita URLs com ID MLB.
            for achado in _LINK_DE_LOJA.finditer(corpo):
                candidato = achado.group(0).rstrip(".,);]").replace("&amp;", "&")
                if (identificar_loja(candidato) == MERCADO_LIVRE
                        and limpar_url(MERCADO_LIVRE, candidato)):
                    return candidato

        # Outros sites podem redirecionar via JavaScript. Em páginas ML sem
        # ID no primeiro destino, tenta abrir uma vez o destino intermediário.
        achado = _LINK_DE_LOJA.search(corpo)
        if achado:
            proximo = achado.group(0).replace("&amp;", "&")
            if proximo != atual:
                atual = proximo
                continue
        if loja_final and final != atual:
            atual = final
            continue
        return final
    return atual


def limpar_url(loja, url):
    """Remove rastreamentos de terceiros e deixa só o endereço do produto.
    Retorna None se o link não for de um produto."""
    p = urlparse(url)
    if loja == AMAZON:
        m = re.search(r"/(?:dp|gp/product|gp/aw/d)/([A-Z0-9]{10})", p.path, re.I)
        return f"https://www.amazon.com.br/dp/{m.group(1).upper()}" if m else None
    if loja == SHOPEE:
        # Além do formato público /product/ e slug-i.shop.item, alguns posts
        # usam o caminho interno /opaanlp/shop/item para links de afiliado.
        m = re.search(r"(?:-i\.(\d+)\.(\d+)|/product/(\d+)/(\d+)|/opaanlp/(\d+)/(\d+))", p.path)
        if not m:
            return None
        loja_id, produto_id = next((a, b) for a, b in
                                   ((m.group(1), m.group(2)), (m.group(3), m.group(4)),
                                    (m.group(5), m.group(6))) if a and b)
        return f"https://shopee.com.br/product/{loja_id}/{produto_id}"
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
_OG_TAG = re.compile(r'<meta\b(?=[^>]*(?:property|name)=["\']og:image["\'])[^>]*>', re.I)
_OG_CONTENT = re.compile(r'\bcontent\s*=\s*(["\'])(.*?)\1', re.I | re.S)
_AMZ_TITULO = re.compile(r'<span[^>]+id="productTitle"[^>]*>(.*?)</span>', re.S)
_AMZ_IMAGEM = re.compile(r'data-old-hires="(https://[^"]+)"|"hiRes":"(https://[^"]+)"')
_CDN_IMAGENS = {
    AMAZON: ("media-amazon.com", "images-amazon.com"),
    ALIEXPRESS: ("alicdn.com", "aliexpress-media.com"),
    SHOPEE: ("susercontent.com", "shopee.com.br"),
    MERCADO_LIVRE: ("mlstatic.com", "mercadolibre.com", "mercadolivre.com.br"),
}


def _imagem_og(texto):
    tag = _OG_TAG.search(texto)
    if not tag:
        return ""
    conteudo = _OG_CONTENT.search(tag.group(0))
    if not conteudo:
        return ""
    import html as _html
    return _html.unescape(conteudo.group(2)).strip()


def _imagem_jsonld(texto):
    """Tenta obter a imagem do objeto Product dos dados estruturados da loja."""
    scripts = re.finditer(
        r"""<script\b(?=[^>]*type=["']application/ld\+json["'])[^>]*>(.*?)</script>""",
        texto, re.I | re.S,
    )

    def percorrer(obj):
        if isinstance(obj, dict):
            tipo = obj.get("@type", "")
            tipos = tipo if isinstance(tipo, list) else [tipo]
            if any(str(t).rsplit("/", 1)[-1].casefold() == "product" for t in tipos):
                imagem = obj.get("image", "")
                imagens = imagem if isinstance(imagem, list) else [imagem]
                for item in imagens:
                    if isinstance(item, str) and item.strip():
                        return item.strip()
                    if isinstance(item, dict):
                        url = item.get("url") or item.get("contentUrl") or item.get("@id")
                        if isinstance(url, str) and url.strip():
                            return url.strip()
            for valor in obj.values():
                achado = percorrer(valor)
                if achado:
                    return achado
        elif isinstance(obj, list):
            for valor in obj:
                achado = percorrer(valor)
                if achado:
                    return achado
        return ""

    for script in scripts:
        try:
            achado = percorrer(json.loads(script.group(1).strip()))
        except (TypeError, ValueError):
            continue
        if achado:
            return html.unescape(achado)
    return ""


def dados_produto(loja, url_limpa):
    """Lê nome e imagem OG da página oficial do produto, quando disponível."""
    if loja not in _CDN_IMAGENS:
        return "", ""
    try:
        r = _sessao.get(url_limpa, timeout=(3, 8))
    except requests.RequestException:
        return "", ""
    if (r.status_code != 200 or identificar_loja(r.url) != loja
            or "captcha" in r.text[:20000].lower()):
        return "", ""
    titulo = _AMZ_TITULO.search(r.text) if loja == AMAZON else None
    titulo = re.sub(r"\s+", " ", titulo.group(1)).strip() if titulo else ""
    imagem = _AMZ_IMAGEM.search(r.text) if loja == AMAZON else None
    imagem = next((g for g in imagem.groups() if g), "") if imagem else ""
    imagem = imagem or _imagem_jsonld(r.text) or _imagem_og(r.text)
    import html as _html
    return _html.unescape(titulo), imagem


def baixar_imagem_oficial(loja, url, referer=""):
    """Baixa imagem somente de um CDN oficial reconhecido da loja."""
    if loja not in _CDN_IMAGENS or not url:
        return None
    host = (urlparse(url).hostname or "").lower()
    if not url.startswith("https://") or not any(
            host == dominio or host.endswith("." + dominio)
            for dominio in _CDN_IMAGENS[loja]):
        return None
    try:
        r = _sessao.get(url, headers={"Referer": referer} if referer else {}, timeout=(3, 6))
    except requests.RequestException:
        return None
    host_final = (urlparse(r.url).hostname or "").lower()
    if not any(host_final == d or host_final.endswith("." + d) for d in _CDN_IMAGENS[loja]):
        return None
    tipo = r.headers.get("content-type", "").split(";", 1)[0].lower()
    if r.status_code == 200 and tipo in {"image/jpeg", "image/png", "image/webp"} and len(r.content) > 2000:
        return r.content
    return None


def foto_produto(loja, url_limpa):
    """Baixa uma imagem do CDN oficial da loja; nunca usa arte do canal fonte."""
    if loja not in _CDN_IMAGENS:
        return None
    candidatas = []
    if loja == AMAZON:
        m = re.search(r"/dp/([A-Z0-9]{10})", url_limpa)
        if m:
            asin = m.group(1)
            candidatas.extend([
                f"https://m.media-amazon.com/images/P/{asin}.01._SCLZZZZZZZ_SL1000_.jpg",
                f"https://m.media-amazon.com/images/P/{asin}.01._SCLZZZZZZZ_.jpg",
                f"https://images-na.ssl-images-amazon.com/images/P/{asin}.01.LZZZZZZZ.jpg",
            ])
    _, imagem = dados_produto(loja, url_limpa)
    if imagem:
        from urllib.parse import urljoin
        candidatas.append(urljoin(url_limpa, imagem))
    for url in candidatas:
        dados = baixar_imagem_oficial(loja, url, url_limpa)
        if dados:
            return dados
    return None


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


def buscar_shopee(palavra, quantidade=20):
    """Busca produtos elegíveis na Affiliate Open API da Shopee."""
    if not (config.SHOPEE_APP_ID and config.SHOPEE_SECRET):
        return []
    query = (
        "{ productOfferV2(keyword:%s,page:1,limit:%d) { "
        "nodes { itemId productName offerLink imageUrl priceMin priceMax "
        "priceDiscountRate commissionRate } pageInfo { page limit hasNextPage } } }"
        % (json.dumps(str(palavra)), max(1, min(int(quantidade), 20)))
    )
    payload = json.dumps({"query": query}, separators=(",", ":"))
    for tentativa in range(2):
        ts = int(time.time())
        assinatura = assinatura_shopee(config.SHOPEE_APP_ID, ts, payload, config.SHOPEE_SECRET)
        cabecalho = {
            "Content-Type": "application/json",
            "Authorization": f"SHA256 Credential={config.SHOPEE_APP_ID}, "
            f"Timestamp={ts}, Signature={assinatura}",
        }
        try:
            resposta = requests.post(SHOPEE_ENDPOINT, data=payload,
                                     headers=cabecalho, timeout=(5, 15))
            dados = resposta.json()
        except (requests.RequestException, ValueError) as e:
            if tentativa == 0:
                time.sleep(1)
                continue
            log.warning("Shopee: busca falhou para '%s': %s", palavra, type(e).__name__)
            return []
        erros = dados.get("errors") or []
        if erros:
            if tentativa == 0:
                time.sleep(1)
                continue
            log.warning("Shopee: API recusou a busca de '%s': %s", palavra,
                        str(erros[0].get("message", "erro"))[:120])
            return []
        resposta = (dados.get("data") or {}).get("productOfferV2") or {}
        return resposta.get("nodes") or []
    return []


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
