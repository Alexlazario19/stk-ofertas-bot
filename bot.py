"""Bot do canal de ofertas: uma rodada por execução.

    python bot.py             -> roda normalmente (posta no canal)
    python bot.py --teste     -> mostra o que postaria, sem postar nada
    python bot.py --verificar -> confere se as configurações estão certas

Na VM, o agendador roda este arquivo a cada 5 minutos.
"""
import fcntl
import logging
import re
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

import config
import agenda
import descricoes
import discord_api
import marca
import lojas
import telegram_api
from banco import Banco
from fontes import CUPONS_VISTOS, coletar

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    datefmt="%d/%m %H:%M:%S",
)
log = logging.getLogger("bot")


class LinksML:
    """Abre o navegador do Mercado Livre só se aparecer oferta de lá."""

    def __init__(self, banco):
        self.banco = banco
        self.gerador = None
        self.desligado = False

    def gerar(self, url):
        if self.desligado:
            return None
        from mercadolivre import GeradorML, SessaoExpirada

        try:
            if self.gerador is None:
                self.gerador = GeradorML().__enter__()
            return self.gerador.gerar(url)
        except SessaoExpirada as e:
            self.desligado = True
            log.error("Mercado Livre: %s", e)
            if self.banco.pode_avisar("ml_sessao"):
                telegram_api.avisar_admin(
                    "A sessão do Mercado Livre expirou. Rode 'python login_ml.py' no seu "
                    "computador e envie o novo ml_sessao.json para a VM. Enquanto isso, "
                    "as ofertas do Mercado Livre ficam de fora."
                )
            return None
        except Exception as e:
            log.exception("Mercado Livre falhou: %s", e)
            if self.banco.pode_avisar("ml_erro"):
                telegram_api.avisar_admin(f"Erro ao gerar link do Mercado Livre: {e}")
            return None

    def fechar(self):
        if self.gerador:
            self.gerador.__exit__(None, None, None)


def _oferta_pronta(oferta, banco, teste):
    if banco.produto_recente(oferta.chave):
        log.info("Já postei esse produto há pouco: %s", oferta.titulo[:60])
        if not teste:
            banco.marcar(oferta.id, "repetido")
        return None
    link = oferta.link_afiliado
    if oferta.loja == lojas.ALIEXPRESS and len(link) > 60:
        # A busca devolve um link de rastreio longo (s.click.../s/...): pede o
        # link curto oficial (s.click.aliexpress.com/e/_xxx) para o produto
        produto = oferta.link or f"https://www.aliexpress.com/item/{oferta.chave.split(':')[-1]}.html"
        curto = lojas.link_aliexpress(produto)
        if curto and len(curto) <= 60:
            link = curto
        log.info("AliExpress: link %s (%d caracteres)", "curto" if len(link) <= 60 else "longo", len(link))
    imagem = lojas.baixar_imagem_oficial(oferta.loja, oferta.imagem, oferta.link) if oferta.imagem else None
    produto = oferta.link or ""
    if not imagem and oferta.loja == lojas.ALIEXPRESS and not produto:
        produto = f"https://www.aliexpress.com/item/{oferta.chave.split(':')[-1]}.html"
    if not imagem and produto:
        imagem = lojas.foto_produto(oferta.loja, produto)
    return oferta.chave, oferta.loja, link, imagem


def _oferta_de_canal(oferta, banco, ml, teste):
    """Descobre a loja do link do canal e gera o link de afiliado.
    Retorna (chave, loja, link, foto) ou None para pular."""
    # Link de loja que não está configurada (ex: Mercado Livre desligado):
    # pula sem nem abrir o link
    loja_previa = lojas.identificar_loja(oferta.link)
    if loja_previa and not lojas.loja_configurada(loja_previa):
        log.info("Pulando '%s' (%s desligado)", oferta.titulo[:60], loja_previa)
        if not teste:
            banco.marcar(oferta.id, "ignorado")
        return None

    url_loja = lojas.resolver_produto(oferta.link)
    loja = lojas.identificar_loja(url_loja)
    url_limpa = lojas.limpar_url(loja, url_loja) if loja else None

    if not loja or not lojas.loja_configurada(loja) or not url_limpa:
        if config.POSTAR_OUTRAS_LOJAS and not loja:
            return None, "Oferta", oferta.link, None
        motivo = ("não é página de produto" if loja and not url_limpa
                  else f"loja {loja or 'desconhecida'} sem configuração")
        log.info("Pulando '%s' (%s)", oferta.titulo[:60], motivo)
        if not teste:
            banco.marcar(oferta.id, "ignorado")
        return None

    chave = lojas.chave_produto(loja, url_limpa)
    if banco.produto_recente(chave):
        log.info("Já postei esse produto há pouco: %s", oferta.titulo[:60])
        if not teste:
            banco.marcar(oferta.id, "repetido")
        return None
    link_final = ml.gerar(url_limpa) if loja == lojas.MERCADO_LIVRE else lojas.GERADORES[loja](url_limpa)
    if not link_final:
        log.warning("Sem link de afiliado para '%s'", oferta.titulo[:60])
        if not teste and not (loja == lojas.MERCADO_LIVRE and ml.desligado):
            banco.marcar(oferta.id, "falhou")
        return None
    # Evita reutilizar artes dos canais de origem, que podem conter a marca
    # de outra página. A foto sempre vem do anúncio original.
    imagem = lojas.foto_produto(loja, url_limpa)
    if not imagem:
        log.info("Sem foto oficial para '%s'; oferta será descartada", oferta.titulo[:60])
    return chave, loja, link_final, imagem


def postar_cupons(banco, loja, teste=False):
    """Post "CUPONS <LOJA>" com arte quando aparecem cupons novos da loja
    (no máximo um por loja a cada CUPONS_INTERVALO_HORAS)."""
    if not lojas.loja_configurada(loja):
        return
    validos = banco.cupons_validos(loja=loja)
    if not validos:
        return
    chave = "" if loja == lojas.ALIEXPRESS else f"_{loja.lower()}"
    codigos = {c for c, _, _ in validos}
    ja_postados = set(filter(None, banco.ler_estado(f"cupons_postados{chave}").split(",")))
    ultimo = float(banco.ler_estado(f"cupons_quando{chave}", "0") or 0)
    if not (codigos - ja_postados) or time.time() - ultimo < config.CUPONS_INTERVALO_HORAS * 3600:
        return
    if loja == lojas.ALIEXPRESS:
        link = lojas.link_aliexpress("https://pt.aliexpress.com/") or ""
        campanhas = lojas.campanhas_aliexpress()
    else:
        link = lojas.encurtar(lojas.link_amazon("https://www.amazon.com.br/") or "", "amazon") or ""
        campanhas = []
    # cupons com valor primeiro, do menor para o maior valor mínimo de compra
    def ordem(c):
        minimo = float(c[2].replace("R$", "").replace(".", "").replace(",", ".").strip() or 0) if c[2] else 0
        return (not c[1], minimo)
    lista = sorted(validos, key=ordem)[:8]
    texto = descricoes.post_cupons(lista, link, campanhas, loja=loja,
                                   prime=lojas.link_prime(banco) if loja == lojas.AMAZON else "")
    arte = marca.arte_cupons(lista[:6], titulo=f"CUPONS {loja.upper()}", tema=loja)
    if teste:
        print("\n" + "-" * 50 + "\n" + texto)
        return
    if telegram_api.postar(texto, arte):
        banco.gravar_estado(f"cupons_postados{chave}", ",".join(sorted(codigos | ja_postados)))
        banco.gravar_estado(f"cupons_quando{chave}", time.time())
        log.info("Post de cupons %s: %s", loja, ", ".join(sorted(codigos)))


def processar(teste=False):
    banco = Banco()
    banco.limpar_antigos()
    ml = LinksML(banco)
    postadas = 0
    da_busca_ali = 0
    da_busca_shopee = 0
    try:
        dos_canais = 0
        ofertas = coletar(banco)
        for cupom, canal, loja_cupom in CUPONS_VISTOS:
            banco.guardar_cupom(cupom, canal, loja_cupom)
        validos = banco.cupons_validos()
        codigos_validos = {c for c, _, _ in validos}
        for oferta in ofertas:
            # Vagas separadas para canais e buscas próprias de cada loja.
            if (dos_canais >= config.MAX_POR_RODADA
                    and da_busca_ali >= config.ALI_POR_RODADA
                    and da_busca_shopee >= (config.SHOPEE_POR_RODADA if config.SHOPEE_BUSCA else 0)):
                break
            if banco.ja_visto(oferta.id):
                continue
            loja_analise = oferta.loja or lojas.identificar_loja(oferta.link) or "desconhecida"
            categoria_analise = descricoes.categoria(oferta.titulo)[0]

            def analisar(situacao):
                if not teste:
                    banco.registrar_analise(oferta.id, loja_analise, categoria_analise, situacao)
            # O mesmo produto às vezes aparece em anúncios diferentes com o mesmo nome
            chave_nome = "nome:" + re.sub(r"[^a-z0-9]", "", oferta.titulo.lower())[:60]
            if banco.produto_recente(chave_nome, dias=1):
                analisar("repetida")
                if not teste:
                    banco.marcar(oferta.id, "repetido")
                continue
            if not oferta.link_afiliado and dos_canais >= config.MAX_POR_RODADA:
                continue
            if config.LIMITE_TOTAL and postadas >= config.LIMITE_TOTAL:
                break
            # Filtro de qualidade: nada muito barato nem com desconto fraco
            preco_validacao = oferta.preco or oferta.preco_pix
            valor = descricoes._valor(preco_validacao)
            if valor <= 0:
                analisar("sem preço válido")
                if not teste:
                    banco.marcar(oferta.id, "sem_preco")
                log.info("Oferta descartada sem preço válido: %s", oferta.titulo[:60])
                continue
            pct = oferta.desconto or descricoes.desconto(preco_validacao, oferta.preco_antigo)
            eh_ml = loja_analise == lojas.MERCADO_LIVRE
            preco_minimo_invalido = (valor < config.ML_PRECO_MIN if eh_ml
                                     else valor < config.PRECO_MIN)
            desconto_fonte_minimo = config.ML_DESCONTO_MIN if eh_ml else config.DESCONTO_MIN_CANAIS
            if (preco_minimo_invalido
                    or (oferta.preco_antigo and pct < desconto_fonte_minimo)):
                analisar("preço ou desconto abaixo do filtro")
                if not teste:
                    banco.marcar(oferta.id, "fraca")
                continue
            desconto_minimo_atual = config.ML_DESCONTO_MIN if eh_ml else config.DESCONTO_MIN
            # No ML, não aplica o piso de 50% do modo noturno; mantém 10% quando
            # o canal informa preço anterior e aceita anúncio sem referência antiga.
            if (desconto_minimo_atual and pct < desconto_minimo_atual
                    and not (eh_ml and not oferta.preco_antigo)):
                analisar("abaixo do mínimo configurado")
                continue  # sem marcar: pode sair de dia, se ainda estiver valendo
            if config.SO_ELETRONICOS and not descricoes.eh_eletronico(oferta.titulo):
                analisar("fora do nicho")
                log.info("Pulando '%s' (não é eletrônico)", oferta.titulo[:60])
                if not teste:
                    banco.marcar(oferta.id, "ignorado")
                continue

            if oferta.link_afiliado:
                # Oferta pronta da busca própria da loja.
                contador_loja = "shopee" if oferta.loja == lojas.SHOPEE else "ali"
                limite_loja = (config.SHOPEE_POR_RODADA if contador_loja == "shopee"
                               else config.ALI_POR_RODADA)
                atual_loja = da_busca_shopee if contador_loja == "shopee" else da_busca_ali
                if atual_loja >= limite_loja:
                    continue
                resultado = _oferta_pronta(oferta, banco, teste)
                if resultado:
                    if contador_loja == "shopee":
                        da_busca_shopee += 1
                    else:
                        da_busca_ali += 1
            else:
                resultado = _oferta_de_canal(oferta, banco, ml, teste)
                if resultado:
                    dos_canais += 1
            if not resultado:
                analisar("link ou duplicidade não passou")
                continue
            chave, nome_loja, link_final, imagem = resultado

            if not imagem and not teste:
                analisar("sem foto oficial")
                banco.marcar(oferta.id, "sem_foto")
                if oferta.link_afiliado:
                    if oferta.loja == lojas.SHOPEE:
                        da_busca_shopee = max(0, da_busca_shopee - 1)
                    else:
                        da_busca_ali = max(0, da_busca_ali - 1)
                else:
                    dos_canais = max(0, dos_canais - 1)
                log.info("Oferta não publicada sem imagem oficial: %s", oferta.titulo[:60])
                continue

            # Link que aparece escrito no post: encurtado (o original continua
            # sendo usado na prévia da loja)
            # Mercado Livre já fornece links de afiliado curtos (meli.la); preserve o link original.
            link_visivel = (link_final if nome_loja == lojas.MERCADO_LIVRE
                            or descricoes.eh_link_curto(link_final)
                            else lojas.encurtar(link_final, nome_loja))
            cupom, cupons_dia = oferta.cupom, []
            if nome_loja == lojas.ALIEXPRESS:
                # Não repassa cupom exclusivo de outro canal; usa os cupons gerais do dia
                if cupom and cupom != "*" and cupom not in codigos_validos and not oferta.cupom_texto:
                    cupom = ""
                if not cupom or cupom == "*":
                    cupons_dia = [c for c, _, _ in validos][:2]
            preco, preco_antigo = oferta.preco, oferta.preco_antigo
            preco_pix, parcelas = oferta.preco_pix, oferta.parcelas
            texto = telegram_api.montar_mensagem(
                oferta.titulo, preco, nome_loja, link_visivel or link_final,
                preco_antigo, cupom, oferta.preco_app,
                oferta.cupom_texto, oferta.preco_cupom,
                moedas=oferta.moedas, cupons_dia=cupons_dia,
                prime=lojas.link_prime(banco) if nome_loja == lojas.AMAZON else "",
                preco_pix=preco_pix, parcelas=parcelas,
                cupom_instrucao=oferta.cupom_instrucao,
                tributos_inclusos=oferta.tributos_inclusos,
                preco_historico=oferta.preco_historico,
            )
            if teste:
                foto = (f"{len(imagem)//1024} KB da loja" if isinstance(imagem, bytes)
                        else imagem or "prévia do link")
                print("\n" + "-" * 50 + f"\n{texto}\n(foto: {foto})")
                postadas += 1
                continue

            imagem = marca.aplicar(imagem)  # marca d'água na foto oficial do anúncio
            if not imagem:
                analisar("foto inválida para publicação")
                banco.marcar(oferta.id, "sem_foto")
                log.info("Oferta não publicada: foto inválida para o Telegram: %s", oferta.titulo[:60])
                continue
            if config.DISCORD_WEBHOOK:
                discord_api.postar(texto, imagem)
            if telegram_api.postar(texto, imagem, link_final):
                banco.marcar(oferta.id, "postado")
                banco.marcar(chave_nome, "postado")
                if chave:
                    banco.marcar(chave, "postado")
                banco.registrar_publicacao(
                    nome_loja, descricoes.categoria(oferta.titulo)[0], oferta.titulo,
                    chave or oferta.id, preco, preco_antigo, oferta.preco_historico,
                )
                analisar("publicada")
                postadas += 1
                log.info("Postado: %s", oferta.titulo[:60])
                time.sleep(config.INTERVALO_POSTS)
        if not config.SILENCIOSO:
            for loja_cupom in (lojas.ALIEXPRESS, lojas.AMAZON):
                postar_cupons(banco, loja_cupom, teste)
    finally:
        ml.fechar()
    log.info("Rodada terminada: %d oferta(s) %s.", postadas, "simuladas" if teste else "postadas")


def verificar():
    ok = True

    def item(nome, certo, dica=""):
        nonlocal ok
        ok &= bool(certo)
        print(f"{'✅' if certo else '❌'} {nome}" + (f"  → {dica}" if not certo and dica else ""))

    bot_ok = False
    if config.TELEGRAM_TOKEN:
        try:
            r = requests.get(
                f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/getMe", timeout=15
            ).json()
            bot_ok = r.get("ok")
        except requests.RequestException:
            pass
    item("Token do bot", bot_ok, "confira TELEGRAM_TOKEN no .env")
    item("Canal definido", config.TELEGRAM_CANAL, "preencha TELEGRAM_CANAL")
    item("Fontes de ofertas", config.CANAIS_FONTE or config.FEEDS, "preencha CANAIS_FONTE")
    print("\nLojas ativas:")
    for loja in (lojas.AMAZON, lojas.SHOPEE, lojas.ALIEXPRESS, lojas.MERCADO_LIVRE):
        print(f"  {'✅' if lojas.loja_configurada(loja) else '⚪'} {loja}")
    if config.ML_ATIVO and not config.ML_SESSAO.exists():
        print("  (Mercado Livre ligado, mas falta o ml_sessao.json: rode login_ml.py)")
    if bot_ok and config.TELEGRAM_CANAL and "--enviar-teste" in sys.argv:
        enviado = telegram_api.postar("✅ Teste do bot de ofertas: está funcionando!")
        item("Mensagem de teste no canal", enviado, "o bot é administrador do canal?")
    print("\nTudo certo!" if ok else "\nCorrija os itens com ❌ e rode de novo.")


def relatorio():
    """Mostra volume publicado e decisões dos filtros sem chamar APIs externas."""
    banco = Banco()
    for dias in (7, 30):
        print(f"\nPUBLICAÇÕES CONFIRMADAS — últimos {dias} dias")
        linhas = banco.relatorio_publicacoes(dias)
        if not linhas:
            print("  Nenhuma publicação registrada nesse período.")
        for loja, categoria, quantidade, ultimo in linhas:
            quando = datetime.fromtimestamp(ultimo, ZoneInfo("America/Sao_Paulo")).strftime("%d/%m %H:%M")
            print(f"  {loja} | {categoria}: {quantidade} | última: {quando}")
    print("\nOFERTAS QUE CHEGARAM AOS FILTROS FINAIS — últimos 7 dias")
    situacoes = banco.resumo_analises(7)
    if not situacoes:
        print("  Sem dados de filtro nesse período.")
    for loja, categoria, situacao, quantidade in situacoes:
        print(f"  {loja} | {categoria} | {situacao}: {quantidade}")
    print("\nCliques e vendas ficam nos painéis de afiliado; este relatório mede o que o bot publicou e filtrou.")


def main():
    if "--relatorio" in sys.argv:
        relatorio()
        return
    if "--verificar" in sys.argv:
        verificar()
        return
    teste = "--teste" in sys.argv
    if not teste and not (config.TELEGRAM_TOKEN and config.TELEGRAM_CANAL):
        sys.exit("Configure TELEGRAM_TOKEN e TELEGRAM_CANAL no .env (rode --verificar).")

    # Impede duas rodadas ao mesmo tempo se uma demorar mais de 10 min
    trava = open(config.PASTA / ".bot.lock", "w")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log.info("Outra rodada ainda está em andamento; saindo.")
        return
    # --repetir N --pausa S: faz N rodadas seguidas com S segundos entre elas
    # (o GitHub só agenda a cada 5 min; assim o bot confere as fontes mais vezes)
    repetir, pausa = 1, 150
    if "--repetir" in sys.argv:
        repetir = int(sys.argv[sys.argv.index("--repetir") + 1])
    if "--pausa" in sys.argv:
        pausa = int(sys.argv[sys.argv.index("--pausa") + 1])
    m = agenda.modo()
    if m == "noite":
        # Madrugada: 1 conferência, no máximo 1 oferta, só desconto alto e sem som
        repetir = 1
        config.LIMITE_TOTAL = 1
        config.DESCONTO_MIN = config.NOITE_DESCONTO_MIN
        config.SILENCIOSO = True
    elif m == "evento":
        # Época de promoção: mais ofertas por conferência
        config.MAX_POR_RODADA += 1
        config.ALI_POR_RODADA += 1
        # Aumenta a cobertura do AliExpress e flexibiliza só a validação de
        # histórico e volume durante o evento, sem afrouxar a avaliação mínima.
        config.ALI_BUSCAS_POR_RODADA = min(config.ALI_BUSCAS_POR_RODADA + 2, 4)
        config.ALI_DESCONTO_MIN = min(config.ALI_DESCONTO_MIN, 5)
        config.ALI_VENDAS_MIN = min(config.ALI_VENDAS_MIN, 10)
        log.info("Evento: AliExpress com %d temas por rodada, queda mínima %d%% e %d vendas mínimas",
                 config.ALI_BUSCAS_POR_RODADA, config.ALI_DESCONTO_MIN, config.ALI_VENDAS_MIN)
    log.info("Modo de postagem: %s | %d canais fonte", m, len(config.CANAIS_FONTE))
    for i, c in enumerate(config.CANAIS_FONTE, 1):
        log.info("  fonte %d: %s", i, c)
    busca_ali = config.ALI_BUSCA
    try:
        for i in range(repetir):
            if i:
                time.sleep(pausa)
            # Busca própria do AliExpress só na 1ª conferência (menos volume)
            config.ALI_BUSCA = busca_ali and i == 0
            processar(teste)
    except Exception as e:
        log.exception("Erro inesperado")
        if not teste:
            banco = Banco()
            if banco.pode_avisar("erro_geral", horas=2):
                telegram_api.avisar_admin(f"O bot teve um erro: {e}")
        raise


if __name__ == "__main__":
    main()
