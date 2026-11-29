"""Testes rápidos, sem internet:  python testes.py"""
import hashlib
import hmac

import lojas
import telegram_api


def testa_identificacao():
    assert lojas.identificar_loja("https://www.amazon.com.br/dp/B0ABCDEFGH") == lojas.AMAZON
    assert lojas.identificar_loja("https://amzn.to/3xyz") == lojas.AMAZON
    assert lojas.identificar_loja("https://shopee.com.br/x-i.123.456") == lojas.SHOPEE
    assert lojas.identificar_loja("https://pt.aliexpress.com/item/100500.html") == lojas.ALIEXPRESS
    assert lojas.identificar_loja("https://produto.mercadolivre.com.br/MLB-1-x") == lojas.MERCADO_LIVRE
    assert lojas.identificar_loja("https://www.magazineluiza.com.br/x") is None
    assert lojas.identificar_loja("https://fakeamazon.com.br/dp/B0ABCDEFGH") is None


def testa_limpeza():
    u = lojas.limpar_url(lojas.AMAZON, "https://www.amazon.com.br/Produto/dp/b0abcdefgh/ref=x?tag=outro-20")
    assert u == "https://www.amazon.com.br/dp/B0ABCDEFGH", u
    assert lojas.limpar_url(lojas.AMAZON, "https://www.amazon.com.br/s?k=fone") is None
    u = lojas.limpar_url(lojas.SHOPEE, "https://shopee.com.br/Fone-i.111.222?sp_atk=abc")
    assert u == "https://shopee.com.br/Fone-i.111.222", u
    u = lojas.limpar_url(lojas.ALIEXPRESS, "https://pt.aliexpress.com/item/1005004757833857.html?aff=x")
    assert u == "https://pt.aliexpress.com/item/1005004757833857.html", u
    u = lojas.limpar_url(
        lojas.MERCADO_LIVRE,
        "https://produto.mercadolivre.com.br/MLB-123456-fone-_JM?matt_tool=999&matt_word=outro#pos",
    )
    assert u == "https://produto.mercadolivre.com.br/MLB-123456-fone-_JM", u
    assert lojas.limpar_url(lojas.MERCADO_LIVRE, "https://www.mercadolivre.com.br/ofertas") is None


def testa_chave():
    a = lojas.chave_produto(lojas.MERCADO_LIVRE, "https://produto.mercadolivre.com.br/MLB-123-x")
    b = lojas.chave_produto(lojas.MERCADO_LIVRE, "https://www.mercadolivre.com.br/p/MLB123")
    assert a == b == "Mercado Livre:MLB123", (a, b)


def testa_assinaturas():
    esperado = hashlib.sha256(b"1231700000000{\"q\":1}seg").hexdigest()
    assert lojas.assinatura_shopee("123", 1700000000, '{"q":1}', "seg") == esperado
    params = {"b": "2", "a": "1"}
    esperado = hmac.new(b"seg", b"a1b2", hashlib.sha256).hexdigest().upper()
    assert lojas.assinatura_ali(params, "seg") == esperado


def testa_amazon():
    import config
    config.AMAZON_TAG = "meucanal-20"
    assert lojas.link_amazon("https://www.amazon.com.br/dp/B0ABCDEFGH") == \
        "https://www.amazon.com.br/dp/B0ABCDEFGH?tag=meucanal-20"


def testa_mensagem():
    m = telegram_api.montar_mensagem("Fone <JBL> & cia", "R$ 99,90", "Amazon", "https://x.com/?a=1&b=2")
    assert "&lt;JBL&gt; &amp; cia" in m and "R$ 99,90" in m and "a=1&amp;b=2" in m


def testa_encurtadores():
    assert lojas.identificar_loja("https://link.amazon/B0hMuE6kj") == lojas.AMAZON
    assert lojas.identificar_loja("https://meli.la/2N3uYkF") == lojas.MERCADO_LIVRE
    assert lojas.identificar_loja("https://s.shopee.com.br/1Lhh") == lojas.SHOPEE
    assert lojas.limpar_url(lojas.AMAZON, "https://link.amazon/B0hMuE6kj") is None  # precisa resolver


def testa_titulo_e_formato():
    t = telegram_api.limpar_titulo("Fone JBL Tune 520BT @nerdofertas #promo | R$ 199,90")
    assert t == "Fone JBL Tune 520BT", t
    m = telegram_api.montar_mensagem("Fone", "R$ 150,00", "Amazon", "https://x", "R$ 200,00", "NERD10")
    assert "25% OFF" in m and "NERD10" in m and "STK OFERTAS" in m and "<s>R$ 200,00</s>" in m


def testa_cupom():
    import fontes
    assert fontes._CUPOM.search("Use o cupom: NERD10 no carrinho").group(1) == "NERD10"
    assert fontes._CUPOM.search("cupom de desconto disponivel") is None
    assert "Ative o cupom" in telegram_api.montar_mensagem("X", "R$ 1", "Amazon", "https://x", cupom="*")


def testa_descricoes():
    import random
    import descricoes
    assert descricoes.categoria("Notebook Acer Core i5")[0] == "notebook"
    assert descricoes.categoria("Esmerilhadeira Bosch 710W")[0] == "ferramenta"
    d = descricoes.destaques("Notebook Acer Aspire Go 15 Core i5 8GB 256GB SSD")
    assert d == ["Memória de 8GB", "Armazenamento de 256GB SSD", "Processador Core i5"], d
    link = "https://www.amazon.com.br/dp/B0F1DJCTFY?tag=alexlazario19-20"
    m = descricoes.montar("Produto X " * 60, "R$ 10", "Amazon", link, rng=random.Random(1))
    import html, re
    assert len(html.unescape(re.sub(r"<[^>]+>", "", m))) <= 1024
    assert f'href="{link}"' in m  # o link está na descrição...
    import html as h, re as r
    assert "alexlazario19" not in h.unescape(r.sub(r"<[^>]+>", "", m))  # ...mas a ID não aparece no texto


def testa_titulo_canal():
    import fontes
    linhas = ["🚨 Precinho Black Label", "HEPTA WORLD Ventilador de Coluna 40cm 3 Velocidades", "R$ 199"]
    assert fontes._titulo(linhas).startswith("HEPTA WORLD"), fontes._titulo(linhas)
    assert fontes._titulo(["Monitor LG 24 IPS 144Hz", "Corre!"]) == "Monitor LG 24 IPS 144Hz"


def testa_legenda_longa():
    import random, descricoes
    link = "https://www.aliexpress.com/item/1005001.html?" + "x=1&" * 200
    m = descricoes.montar("Pulseira para Apple Watch Series 10 11 46mm 42mm 9 7 8 5 SE " * 3, "R$ 10", "AliExpress", link, rng=random.Random(2))
    assert len(html_visivel(m).encode("utf-16-le")) // 2 <= 1024


def html_visivel(m):
    import html, re
    return html.unescape(re.sub(r"<[^>]+>", "", m))


def testa_titulo_cupom():
    import fontes
    assert fontes._titulo(["15% OFF acima de R$ 100, limite R$ 30 OFF: ITAUPRIMEBF", "Kit 5 Potes de Vidro Hermético"]) == "Kit 5 Potes de Vidro Hermético"


def testa_encurtador():
    import lojas
    class R:
        status_code = 200
        text = "https://tinyurl.com/2abc3def"
    lojas.requests.get, original = (lambda *a, **k: R()), lojas.requests.get
    try:
        assert lojas.encurtar("https://www.amazon.com.br/dp/X?tag=a-20", "Amazon") == "https://tinyurl.com/2abc3def"
    finally:
        lojas.requests.get = original
    import random, descricoes
    m = descricoes.montar("Fone", "R$ 10", "Amazon", "https://tinyurl.com/2abc3def", rng=random.Random(1))
    assert "🔗 https://tinyurl.com/2abc3def" in m and "t.me/STKOFERTAS" in m


def testa_eletronicos():
    import descricoes as d
    for t in ["Notebook Acer Aspire Go 15", "Fone JBL Tune 520BT", "Carregador Xiaomi 120W",
              "Smartwatch Amazfit Bip 5", "Air Fryer Mondial 4L", "Esmerilhadeira Bosch 710W",
              "Panela Elétrica de Arroz Mondial", "Parafusadeira Furadeira 12V"]:
        assert d.eh_eletronico(t), t
    for t in ["Pack Ração Úmida Pedigree", "Finish Detergente Lava Louças", "Kit Body Splash Árabe",
              "Calça Jeans Masculina", "Jogo de Panelas Tramontina 5 peças", "Panela de Pressão 4,5L",
              "Jogo de Chaves Combinadas 12 peças", "Frigideira Antiaderente 24cm"]:
        assert not d.eh_eletronico(t), t


def testa_cupom_aliexpress():
    import fontes
    t, final = fontes._calcular_cupom({"code_value": "R$30,00", "code_mini_spend": "R$200,00"}, 287.0)
    assert t == "R$ 30,00 OFF acima de R$ 200,00" and final == "R$ 257,00", (t, final)
    assert fontes._calcular_cupom({"code_value": "US $5.00", "code_mini_spend": "US $30"}, 287.0) == ("", "")
    t, final = fontes._calcular_cupom({"code_value": "R$30,00", "code_mini_spend": "R$400,00"}, 287.0)
    assert final == ""  # não atinge o mínimo


def testa_discord_markdown():
    import discord_api
    m = discord_api._para_markdown('<b>OFERTA</b>\n<s>R$ 10</s> <code>CUPOM1</code>\n<a href="https://x.com/?a=1&amp;b=2">Compre</a>')
    assert m == "**OFERTA**\n~~R$ 10~~ `CUPOM1`\n[Compre](https://x.com/?a=1&b=2)", m


def testa_agenda():
    import datetime as dt
    import agenda, config
    assert agenda.black_friday(2026) == dt.date(2026, 11, 27)
    tz = agenda.FUSO
    assert agenda.modo(dt.datetime(2026, 11, 30, 3, tzinfo=tz)) == "evento"   # Cyber Monday
    assert agenda.modo(dt.datetime(2026, 12, 1, 3, tzinfo=tz)) == "noite"
    assert agenda.modo(dt.datetime(2026, 12, 1, 15, tzinfo=tz)) == "normal"
    assert agenda.modo(dt.datetime(2026, 12, 12, 3, tzinfo=tz)) == "evento"   # 12.12
    config.DATAS_EVENTO = "2027-07-08..2027-07-10"
    assert agenda.modo(dt.datetime(2027, 7, 9, 3, tzinfo=tz)) == "evento"     # Prime Day
    config.DATAS_EVENTO = ""


def testa_cupons_validos():
    import pathlib, tempfile, cupons, banco, descricoes
    b = banco.Banco(pathlib.Path(tempfile.mkdtemp()) / "t.db")
    for texto, canal in [("Cupom: AFFBF01 ou BLACKAE1", "a"), ("Cupom: AFFBF01", "b"),
                         ("R$ 16 OFF em R$ 80: NERD1", "a"), ("R$ 30 OFF em R$ 199: BLACKAE1", "c")]:
        for c in cupons.extrair(texto):
            b.guardar_cupom(c, canal)
    validos = b.cupons_validos()
    assert {c for c, _, _ in validos} == {"AFFBF01", "BLACKAE1"}, validos  # NERD1 só em 1 canal
    post = descricoes.post_cupons(validos, "https://s.click.aliexpress.com/e/_x")
    assert "R$ 30 OFF acima de R$ 199" in post and "<code>AFFBF01</code>" in post and "NERD1" not in post
    m = descricoes.montar("Fone", "R$ 10", "AliExpress", "https://s.click.aliexpress.com/e/_y",
                          moedas=59, cupons_dia=["AFFBF01", "BLACKAE1"])
    assert "+ 59 moedas" in m and "Cupons do dia" in m


def testa_cupom_exclusivo():
    import cupons
    assert [c.codigo for c in cupons.extrair("Cupom: LIBRETX56XB ou AFFBF03")] == ["AFFBF03"]


def testa_cupons_amazon():
    import pathlib, tempfile, cupons, banco, descricoes
    b = banco.Banco(pathlib.Path(tempfile.mkdtemp()) / "t.db")
    texto = "🚨 Cupom Amazon\n🏷 R$15 OFF em R$60: 15OFFDOMINGO\n🛒 https://link.amazon/B0aP7abwq"
    assert cupons.loja_do_cupom(texto, ["https://link.amazon/B0aP7abwq"]) == "Amazon"
    for canal in ("a", "b"):
        for c in cupons.extrair(texto):
            b.guardar_cupom(c, canal, "Amazon")
    b.guardar_cupom(cupons.Cupom("AFFBF01"), "a")
    b.guardar_cupom(cupons.Cupom("AFFBF01"), "b")
    assert b.cupons_validos(loja="Amazon") == [("15OFFDOMINGO", "R$ 15", "R$ 60")]
    assert [c for c, _, _ in b.cupons_validos()] == ["AFFBF01"]
    post = descricoes.post_cupons(b.cupons_validos(loja="Amazon"), "https://tinyurl.com/x", loja="Amazon",
                                  prime="https://tinyurl.com/stk-prime")
    assert "CUPONS AMAZON" in post and "R$ 15 OFF acima de R$ 60" in post
    assert "Ative as notificações" in post and "Prime grátis" in post


def testa_link_curto():
    import random, descricoes
    m = descricoes.montar("Fone", "R$ 10", "AliExpress", "https://s.click.aliexpress.com/e/_abc", rng=random.Random(1))
    assert "🔗 https://s.click.aliexpress.com/e/_abc" in m
    m = descricoes.montar("Fone", "R$ 10", "Amazon", "https://www.amazon.com.br/dp/X?tag=a-20", rng=random.Random(1))
    assert "🔗" not in m and 'href="https://www.amazon.com.br/dp/X?tag=a-20"' in m


if __name__ == "__main__":
    for nome, f in list(globals().items()):
        if nome.startswith("testa_"):
            f()
            print("ok ", nome)
    print("Todos os testes passaram.")
