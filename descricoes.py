"""Descrições próprias do STK OFERTAS.

Nada do texto do canal de origem é reaproveitado: o bot usa só o nome do
produto, o preço e o cupom. A descrição é montada aqui, com frases do canal
escolhidas pela categoria do produto, os destaques técnicos tirados do nome
(ex: "8GB", "Core i5", "75Hz") e variações aleatórias para não repetir.
"""
import html
import random
import re

ASSINATURA = "📢 <b>STK OFERTAS</b>\n🚀 Mais ofertas e cupons: https://t.me/STKOFERTAS"
LIMITE = 1000  # margem abaixo dos 1024 do Telegram

CHAMADAS = [
    "🛍️ DESTAQUE DE PRODUTO",
    "📌 OFERTA PARA CONFERIR",
    "🔎 PREÇO ATUAL DO ANÚNCIO",
    "💻 DESTAQUE PARA O SETUP",
]

# Texto clicável do link: a ID de afiliado fica dentro do link, sem aparecer no post
CHAMADA_LINK = [
    "👉 VER PRODUTO E CONDIÇÕES",
    "🛒 CONFERIR NO ANÚNCIO",
    "🔎 ABRIR PRODUTO",
    "🛍️ VER DETALHES",
]
CHAMADA_LINK_CURTO = [
    "👇 Ver produto:",
    "🛒 Conferir anúncio:",
    "🔎 Abrir produto:",
    "🛍️ Detalhes no link:",
]

# categoria: (palavras-chave, emoji, frases de gancho)
CATEGORIAS = [
    ("notebook", ("notebook", "laptop", "macbook", "chromebook"), "💻", [
        "Notebook novo pra trabalhar, estudar e maratonar sem travar!",
        "Hora de aposentar o notebook velho, olha esse preço!",
        "Desempenho de sobra pro dia a dia num preço que cabe no bolso.",
    ]),
    ("monitor", ("monitor",), "🖥️", [
        "Upgrade no setup: mais tela, mais conforto e mais produtividade!",
        "Monitor bom e barato pra jogar, trabalhar e assistir.",
        "Seu setup merece essa tela nova!",
    ]),
    ("tv", ("smart tv", " tv ", "televis", "tv 4k", "qled", "oled"), "📺", [
        "Cinema em casa sem gastar uma fortuna!",
        "Imagem top pra assistir filmes, séries e o futebol!",
        "TV nova pra sala com preço de ocasião.",
    ]),
    ("audio", ("fone", "headset", "headphone", "earbud", "caixa de som", "soundbar", "speaker",
                "alto-falante", "alto falante", "altofalante", "caixa acustica", "caixa acústica",
                "jbl", "airpods"), "🎧", [
        "Som de qualidade pra curtir música, jogos e chamadas!",
        "Áudio caprichado sem pesar no bolso.",
        "Pra quem não abre mão de um som de respeito!",
    ]),
    ("celular", ("smartphone", "celular", "iphone", "galaxy", "redmi", "xiaomi", "motorola", "moto g"), "📱", [
        "Celular novo com preço que faz sentido!",
        "Troca de celular agora com esse precinho!",
        "Câmera, bateria e desempenho num preço camarada.",
    ]),
    ("hardware", ("placa de v", "rtx", "radeon", "geforce", "processador", "ryzen", "intel core",
                  "ssd", "nvme", "memória ram", "memoria ram", "ddr4", "ddr5", "fonte ", "gabinete",
                  "placa mãe", "placa-mãe", "water cooler"), "🧩", [
        "Upgrade no PC com preço de respeito!",
        "Bora turbinar esse PC? Preço excelente!",
        "Peça boa pra montar ou melhorar o setup.",
    ]),
    ("periferico", ("teclado", "mouse", "mousepad", "webcam", "microfone", "controle", "joystick"), "⌨️", [
        "Periférico bom faz toda diferença no dia a dia!",
        "Setup mais completo gastando pouco.",
        "Pra jogar e trabalhar com mais conforto!",
    ]),
    ("setup", ("cadeira gamer", "cadeira ergon", "cadeira escritório", "cadeira escritorio",
               "cadeira de escritório", "cadeira de escritorio", "cadeira reclinável", "cadeira reclinavel",
               "suporte monitor", "suporte notebook", "mesa gamer", "mesa para computador",
               "mesa de escritório", "mesa de escritorio"), "🪑", [
        "Setup completo pra jogar e trabalhar com conforto!",
        "Cadeira boa é investimento na saúde e produtividade!",
        "Seu cantinho gamer merece esse upgrade!",
    ]),
    ("games", ("playstation", "ps5", "ps4", "xbox", "nintendo", "switch", "jogo para", "jogo ps", "jogo xbox", "game"), "🎮", [
        "Gamer que é gamer não deixa passar essa!",
        "Diversão garantida com esse preço!",
        "Bora jogar gastando menos!",
    ]),
    ("ferramenta", ("esmerilhadeira", "furadeira", "parafusadeira", "serra", "lixadeira", "bosch",
                    "makita", "dewalt", "black+decker", "chave de", "jogo de chaves", "alicate",
                    "compressor", "lavadora de alta"), "🛠️", [
        "Ferramenta boa pra obra, reforma e consertos de casa!",
        "Pra quem gosta de fazer tudo por conta própria!",
        "Qualidade profissional num preço que compensa.",
    ]),
    ("cozinha", ("air fryer", "fritadeira", "panela", "liquidificador", "cafeteira", "micro-ondas",
                 "microondas", "batedeira", "mixer", "geladeira", "fogão", "cooktop", "processador de alimentos"), "🍳", [
        "Cozinha mais prática com esse preço!",
        "Facilita a vida na cozinha e ainda economiza!",
        "Pra cozinhar melhor gastando menos.",
    ]),
    ("casa", ("aspirador", "robô", "ventilador", "ar condicionado", "colchão", "travesseiro",
              "lâmpada", "lampada", "cadeira", "mesa", "organizador", "jogo de cama"), "🏠", [
        "Mais conforto pra sua casa num preço ótimo!",
        "Casa arrumada e confortável gastando pouco.",
        "Achado bom pra deixar a casa do seu jeito!",
    ]),
    ("suplemento", ("creatina", "whey", "proteína", "proteina", "pré-treino", "pre-treino", "vitamina",
                    "colágeno", "colageno"), "💪", [
        "Bora focar no treino gastando menos!",
        "Suplemento com preço de academia que vale a pena!",
        "Shape em dia e bolso feliz!",
    ]),
    ("beleza", ("perfume", "body splash", "shampoo", "hidratante", "maquiagem", "protetor solar",
                "secador", "chapinha", "barbeador"), "✨", [
        "Autocuidado com preço camarada!",
        "Pra ficar ainda mais bonito(a) gastando pouco!",
        "Mimo pra você com desconto de verdade.",
    ]),
]
GENERICO = ("geral", (), "🛍️", [
    "Achado com preço muito bom, vale conferir!",
    "Promoção boa demais pra deixar passar!",
    "Preço excelente, aproveita enquanto dura!",
])

# Destaques técnicos tirados do nome do produto
ESPECIFICACOES = [
    (r"\b(core\s?i[3579](?:[- ]\d{3,5}\w*)?|ryzen\s?[3579](?:\s?\d{4}\w*)?|apple\s?m[1-4]\w*)\b", "Processador {0}"),
    (r"\b(\d{2,3})\s?hz\b", "Taxa de atualização de {0}Hz"),
    (r"\b(\d{2})(?:\"|''|”|\s?pol(?:egadas)?\b)", "Tela de {0} polegadas"),
    (r"\b(4k|8k|full hd|fhd|qhd|2k|uhd)\b", "Resolução {0}"),
    (r"\b(\d{3,4})\s?w\b", "Potência de {0}W"),
    (r"\b(\d{1,2}(?:[.,]\d)?)\s?l(?:itros)?\b", "Capacidade de {0} litros"),
    (r"\b(rgb)\b", "Iluminação RGB"),
    (r"\b(bluetooth(?:\s?\d(?:\.\d)?)?)\b", "Conexão {0}"),
    (r"\b(wi-?fi\s?\d?)\b", "Conexão {0}"),
    (r"\b(\d{4,5})\s?mah\b", "Bateria de {0}mAh"),
    (r"\b(\d{2,3})\s?mp\b", "Câmera de {0}MP"),
    (r"\b(freesync|g-?sync)\b", "Tecnologia {0}"),
    (r"\b(sem fio|wireless)\b", "Sem fio"),
    (r"\b(\d{1,2}(?:[.,]\d)?)\s?kg\b", "{0}kg"),
]
_GB_SSD = re.compile(r"\b(\d{3,4}|[12])\s?(gb|tb)\s?(?:de\s)?(ssd|nvme|hd|emmc)\b", re.I)
_GB_RAM = re.compile(r"\b(\d{1,2})\s?gb\b(?!\s?(?:de\s)?(?:ssd|nvme|hd|emmc))(?:\s?(?:de\s)?(?:ram|ddr\d))?", re.I)


# Categorias que contam como "eletrônicos e parecidos"
# (cozinha e ferramenta não fazem parte do nicho do canal)
CATEGORIAS_ELETRONICAS = {"notebook", "monitor", "tv", "audio", "celular", "hardware",
                          "periferico", "games", "setup"}
ELETRONICOS_EXTRA = (
    "carregador", "cabo usb", "usb-c", "usb c", "power bank", "powerbank", "smartwatch",
    "relógio inteligente", "relogio inteligente", "smartband", "smart band", "câmera", "camera",
    "drone", "roteador", "wi-fi", "wifi", "alexa", "echo dot", "kindle", "ipad",
    "projetor", "impressora", "pendrive", "pen drive", "cartão de memória", "cartao de memoria",
    "hd externo", "ssd externo", "lâmpada inteligente", "lampada inteligente", "tomada inteligente",
    "smart", "bluetooth", "led rgb", "fita led", "ring light", "nobreak", "estabilizador",
    "aspirador robô", "robô aspirador", "ar condicionado", "eletrônico", "eletronico",
    "console", "hub usb", "adaptador", "suporte para notebook", "microfone", "webcam", "gps",
    "gpu", "placa de vídeo", "placa de video", "cadeira gamer", "cadeira ergon",
    "air cooler", "water cooler", "cooler para processador", "cooler de cpu",
    "cooler para gabinete", "fan para gabinete", "ventoinha para pc", "ventoinha de pc",
    "fan de pc",
    "cadeira escritório", "cadeira escritorio", "cadeira reclinável", "cadeira reclinavel",
    "mesa gamer", "automação residencial", "automacao residencial", "tomada smart",
    "interruptor inteligente", "controle infravermelho wifi", "sensor inteligente",
    "relé smart", "rele smart", "fechadura inteligente", "lâmpada compatível com alexa",
    "lampada compativel com alexa",
    "painel solar", "placa solar", "energia solar", "inversor", "bateria", "pilha recarregável",
)
NAO_ELETRONICOS = ("mixer", "liquidificador", "batedeira", "air fryer", "airfryer",
                   "fritadeira", "sanduicheira", "panela elétrica", "panela eletrica",
                   "micro-ondas", "microondas", "chaleira elétrica", "chaleira eletrica",
                   "geladeira", "frigobar", "processador de alimentos", "espremedor", "torradeira",
                   "toothbrush", "sonicare", "oral-b", "oral b",
                   "escova de dentes elétrica", "escova de dentes eletrica",
                   "cafeteira", "coffee maker", "coffeemaker", "maquina de cafe", "jogo de chaves", "jogo de cama", "jogo de copos", "jogo de pratos", "jogo de panelas", "conjunto de panelas", "kit de panelas", "frigideira",
                   "faqueiro", "talheres", "purificador", "refil para escova", "refil escova",
                   "escova elétrica", "escova eletrica", "escova dental", "escova de dentes",
                   "ração", "racao", "detergente", "sabão", "sabao", "perfume", "body splash",
                   "shampoo", "creatina", "whey", "camiseta", "calça", "calca", "tênis", "tenis",
                   "vinho", "cerveja", "chocolate", "fralda", "papel higiênico",
                   # Produtos veterinários e para animais não fazem parte do nicho.
                   "nexgard", "antipulgas", "vermífugo", "vermifugo", "vermífugos", "vermifugos",
                   "medicamento veterinário", "medicamento veterinario", "petisco", "coleira",
                   "para cães", "para caes", "cães", "caes", "para gatos", "gato", "gatos",
                   "para cachorro", "para cachorros", "para pets", "cães e gatos", "caes e gatos",
                   "areia para gato", "areia para gatos",
                   "tabletes",
                   "ventilador de mesa", "ventilador de teto", "ventilador portátil",
                   "ventilador portatil", "mini ventilador", "ventilador usb",
                   "capa para cadeira", "capa de cadeira", "capa cadeira gamer",
                   "capa para cadeira gamer", "capa de cadeira gamer",
                   "capa protetora para cadeira", "capa protetora de cadeira",
                   "capa para assento de cadeira", "revestimento para cadeira",
                   "revestimento de cadeira")


def eh_eletronico(titulo):
    t = f" {titulo.lower()} "
    if any(p in t for p in NAO_ELETRONICOS):
        return False
    return (categoria(titulo)[0] in CATEGORIAS_ELETRONICAS
            or any(p in t for p in ELETRONICOS_EXTRA)
            or bool(re.search(r"\btablets?\b", t)))


def categoria(titulo):
    t = f" {titulo.lower()} "
    for nome, chaves, emoji, frases in CATEGORIAS:
        if any(c in t for c in chaves):
            return nome, emoji, frases
    return GENERICO[0], GENERICO[2], GENERICO[3]


def destaques(titulo, maximo=3):
    t = titulo
    itens = []
    m = _GB_RAM.search(t)
    if m and int(m.group(1)) <= 64:
        itens.append(f"Memória de {m.group(1)}GB")
    m = _GB_SSD.search(t)
    if m:
        itens.append(f"Armazenamento de {m.group(1)}{m.group(2).upper()} {m.group(3).upper()}")
    for padrao, modelo in ESPECIFICACOES:
        m = re.search(padrao, t, re.I)
        if m:
            valor = m.group(1).strip()
            if modelo.startswith(("Resolução", "Conexão", "Tecnologia")):
                valor = valor.upper() if len(valor) <= 4 else valor[0].upper() + valor[1:]
            elif modelo.startswith("Processador"):
                valor = valor[0].upper() + valor[1:]
            item = modelo.format(valor)
            if item not in itens:
                itens.append(item)
        if len(itens) >= maximo:
            break
    return itens[:maximo]


def nome_curto(titulo, limite=75):
    """'Monitor Samsung 32" FHD,75 Hz,Freesync, HDMI' -> 'Monitor Samsung 32" FHD'"""
    t = re.sub(r"[@#]\w+", "", titulo)
    t = re.sub(r"\s*[|•–]\s*R\$.*$", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" -|•:,")
    partes = re.split(r"\s*[,|]\s*|\s+-\s+", t)
    curto = partes[0]
    if len(curto) < 25 and len(partes) > 1:
        curto = f"{curto} {partes[1]}"
    if len(curto) > limite:
        curto = curto[:limite].rsplit(" ", 1)[0] + "…"
    return curto


def _valor(preco):
    """Converte preços BRL comuns (R$ 1.299,90 ou 1299.90) em número."""
    texto = re.sub(r"[^\d,.]", "", str(preco or ""))
    if not re.search(r"\d", texto):
        return 0.0
    if "," in texto:
        inteiro, decimal = texto.rsplit(",", 1)
        inteiro = re.sub(r"\D", "", inteiro)
        decimal = re.sub(r"\D", "", decimal)
        texto = f"{inteiro}.{decimal}" if decimal else inteiro
    elif texto.count(".") > 1 or ("." in texto and len(texto.rsplit(".", 1)[1]) == 3):
        texto = texto.replace(".", "")
    try:
        valor = float(texto)
        return valor if valor > 0 and valor < float("inf") else 0.0
    except ValueError:
        return 0.0


def desconto(preco, preco_antigo):
    if preco_antigo and preco and _valor(preco_antigo) > _valor(preco) > 0:
        return round(100 - _valor(preco) / _valor(preco_antigo) * 100)
    return 0


ENCURTADORES_OFICIAIS = ("s.click.aliexpress.com", "a.aliexpress.com", "s.shopee.com.br", "shope.ee",
                         "amzn.to", "a.co", "link.amazon",
                         "tinyurl.com", "is.gd", "meli.la")


def post_cupons(validos, link, campanhas=(), loja="AliExpress", prime=""):
    """Post com os cupons gerais da loja no momento."""
    e = html.escape
    linhas = [f"<b>🎟️ CUPONS {e(loja.upper())} ATIVOS 🎟️</b>", ""]
    if campanhas:
        linhas += [f"📅 Em destaque: {e(' • '.join(campanhas))}", ""]
    com_valor = [c for c in validos if c[1]]
    sem_valor = [c for c in validos if not c[1]]
    for codigo, valor, minimo in com_valor:
        acima = f" acima de {e(minimo)}" if minimo else ""
        linhas.append(f"💎 {e(valor)} OFF{acima}: <code>{e(codigo)}</code>")
    if sem_valor:
        linhas.append("🏷️ " + " | ".join(f"<code>{e(c)}</code>" for c, _, _ in sem_valor))
    linhas += ["", "💡 Toque no código para copiar e use no carrinho."]
    if loja == "Amazon":
        linhas.append("⚠️ Confira as regras: muitos cupons valem só para produtos vendidos e entregues pela Amazon.")
    linhas.append("⏳ Cupons são limitados e podem acabar a qualquer momento!")
    if link:
        linhas += ["", f"<b>👇 Aproveite na {e(loja)}:</b>", f"🔗 {e(link)}"]
    if prime:
        linhas.append(f"👑 Teste o Prime grátis por 30 dias: {e(prime)}")
    linhas += ["", "🔔 Ative as notificações do canal para não perder nenhum cupom!", "", ASSINATURA]
    return "\n".join(linhas)


def eh_link_curto(link):
    return _link_curto(link)


def _link_curto(link):
    host = re.sub(r"^https?://", "", link).split("/")[0].lower()
    return host in ENCURTADORES_OFICIAIS and len(link) <= 80


def montar(titulo, preco, loja, link, preco_antigo="", cupom="", rng=random, preco_app="",
           cupom_texto="", preco_cupom="", moedas=0, cupons_dia=(), prime="",
           preco_pix="", parcelas="", cupom_instrucao="", tributos_inclusos=False,
           preco_historico=""):
    """Oferta direta: preço e condições primeiro, sem urgência ou desconto inventado."""
    e = html.escape
    _, emoji, frases = categoria(titulo)
    linhas = [f"{emoji} <b>{e(nome_curto(titulo))}</b>", f"🏪 Loja: <b>{e(loja)}</b>"]
    itens = destaques(titulo)
    if itens:
        linhas += [f"• {e(i)}" for i in itens[:2]]

    if preco_pix and preco_pix != preco:
        linhas.append(f"💵 <b>{e(preco_pix)}</b> no Pix")
        if preco:
            linhas.append(f"💳 {e(preco)} em outras formas de pagamento")
    elif preco:
        linhas.append(f"💵 Preço anunciado: <b>{e(preco)}</b>")
    if loja == "AliExpress" and preco_historico:
        linhas.append(f"📊 {e(preco_historico)} no histórico observado pelo STK")
    if preco_app:
        linhas.append(f"📱 No app: <b>{e(preco_app)}</b>")
    if parcelas:
        linhas.append(f"💳 Parcelamento: {e(parcelas)}")
    if loja == "AliExpress":
        if tributos_inclusos:
            linhas.append("🇧🇷 Impostos informados como incluídos no preço")
        else:
            linhas.append("🧾 Confira o total com impostos no carrinho antes de pagar")
        if moedas:
            linhas.append(f"🪙 {moedas} moedas indicadas no app")
    if cupom_instrucao:
        linhas.append(f"🏷️ Como aplicar: {e(cupom_instrucao)}")
    elif cupom == "*":
        linhas.append("🏷️ Ative o cupom na página do produto")
    elif cupom and cupom_texto:
        final = f" — estimativa: <b>{e(preco_cupom)}</b>" if preco_cupom else ""
        linhas.append(f"🏷️ Cupom <code>{e(cupom)}</code>: {e(cupom_texto)}{final}")
    elif cupom:
        linhas.append(f"🏷️ Use o cupom: <code>{e(cupom)}</code>")

    if _link_curto(link):
        linhas += ["", f"🔗 Ver oferta: {e(link)}"]
    else:
        linhas += ["", f"🔗 <a href=\"{e(link, quote=True)}\">Abrir anúncio</a>"]

    if prime:
        linhas.append(f"👑 Conheça o teste grátis do Prime: {e(prime)}")

    linhas += ["", "ℹ️ Preço e disponibilidade podem mudar. Confira no anúncio.", ASSINATURA]

    # Legenda de foto no Telegram: no máximo 1024 caracteres visíveis
    def tamanho():
        visivel = html.unescape(re.sub(r"<[^>]+>", "", "\n".join(linhas)))
        return len(visivel.encode("utf-16-le")) // 2

    while tamanho() > LIMITE and any(l.startswith("• ") for l in linhas):
        linhas.remove(next(l for l in reversed(linhas) if l.startswith("• ")))
    if tamanho() > LIMITE:
        linhas = [l for l in linhas if not l.startswith("<i>")]
    return "\n".join(linhas)
