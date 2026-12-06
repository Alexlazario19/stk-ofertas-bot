"""Gera links de afiliado do Mercado Livre usando um navegador logado.

O Mercado Livre não tem API pública para isso. Então o bot abre o
"Gerador de link" do painel de afiliados com a sua sessão salva
(ml_sessao.json, criada pelo login_ml.py), cola a URL do produto e
copia o link que o painel devolve.

Se o Mercado Livre mudar o layout do painel, ajuste as listas de
seletores abaixo (SELETORES_CAMPO e SELETORES_BOTAO).
"""
import logging
import os
import random
import re
import time

import config

log = logging.getLogger("mercadolivre")

URL_GERADOR = os.getenv(
    "ML_URL_GERADOR", "https://www.mercadolivre.com.br/afiliados/linkbuilder"
)

SELETORES_CAMPO = [
    "textarea",
    "input[type='url']",
    "input[placeholder*='URL' i]",
    "input[placeholder*='link' i]",
    "input[type='text']",
]
SELETORES_BOTAO = [
    "button:has-text('Gerar')",
    "button:has-text('Criar')",
    "[role='button']:has-text('Gerar')",
]
SELETORES_ETIQUETA = [
    "input[placeholder*='etiqueta' i]",
    "input[name*='tag' i]",
]

LINK_GERADO = re.compile(
    r"https://(?:(?:www\.)?mercadolivre\.com(?:\.br)?/(?:sec|social)/|(?:www\.)?meli\.la/)[A-Za-z0-9_\-/?=&.]+"
)


class SessaoExpirada(Exception):
    """O Mercado Livre pediu login de novo."""


class GeradorML:
    """Use com 'with': abre o navegador uma vez e gera vários links."""

    def __init__(self, visivel=False):
        self.visivel = visivel
        self._pw = self._navegador = self._contexto = self._pagina = None

    def __enter__(self):
        from playwright.sync_api import sync_playwright

        if not config.ML_SESSAO.exists():
            raise SessaoExpirada("Arquivo ml_sessao.json não encontrado. Rode login_ml.py.")
        try:
            self._pw = sync_playwright().start()
            self._navegador = self._pw.chromium.launch(headless=not self.visivel)
            self._contexto = self._navegador.new_context(
                storage_state=str(config.ML_SESSAO),
                user_agent=config.USER_AGENT,
                locale="pt-BR",
                viewport={"width": 1280, "height": 900},
            )
            self._pagina = self._contexto.new_page()
            return self
        except Exception:
            self._fechar()
            raise

    def __exit__(self, *exc):
        try:
            # Salva os cookies renovados: ajuda a sessão a durar mais
            if self._contexto and not self._sessao_caiu():
                self._contexto.storage_state(path=str(config.ML_SESSAO))
        finally:
            self._fechar()

    def _fechar(self):
        for item in (self._contexto, self._navegador):
            try:
                item and item.close()
            except Exception:
                pass
        if self._pw:
            try:
                self._pw.stop()
            except Exception:
                pass
        self._pagina = self._contexto = self._navegador = self._pw = None

    def _sessao_caiu(self):
        url = (self._pagina.url if self._pagina else "") or ""
        return any(p in url for p in ("/login", "lgz", "/jms/", "registration"))

    def _primeiro(self, seletores, timeout=8000):
        for sel in seletores:
            loc = self._pagina.locator(sel).first
            try:
                loc.wait_for(state="visible", timeout=timeout)
                return loc
            except Exception:
                timeout = 1500  # os próximos testes são rápidos
        return None

    def gerar(self, url_produto):
        pagina = self._pagina
        pagina.goto(URL_GERADOR, wait_until="domcontentloaded", timeout=45000)
        pagina.wait_for_timeout(random.randint(1500, 3000))
        if self._sessao_caiu():
            raise SessaoExpirada("O Mercado Livre pediu login de novo.")

        campo = self._primeiro(SELETORES_CAMPO)
        if not campo:
            self._print_erro()
            raise RuntimeError("Não achei o campo de URL no gerador do Mercado Livre.")
        campo.fill("")
        campo.type(url_produto, delay=random.randint(10, 30))

        if config.ML_ETIQUETA:
            etiqueta = self._primeiro(SELETORES_ETIQUETA, timeout=1500)
            if etiqueta:
                try:
                    etiqueta.fill(config.ML_ETIQUETA)
                except Exception:
                    pass

        botao = self._primeiro(SELETORES_BOTAO, timeout=4000)
        if not botao:
            self._print_erro()
            raise RuntimeError("Não achei o botão 'Gerar' no gerador do Mercado Livre.")
        botao.click()

        fim = time.time() + 20
        while time.time() < fim:
            link = self._procurar_link()
            if link:
                return link
            pagina.wait_for_timeout(700)
        self._print_erro()
        return None

    def _procurar_link(self):
        pagina = self._pagina
        # O link costuma aparecer num campo de texto ou no corpo da página
        try:
            valores = pagina.eval_on_selector_all(
                "input, textarea", "els => els.map(e => e.value || '')"
            )
        except Exception:
            valores = []
        for texto in valores + [pagina.content()]:
            m = LINK_GERADO.search(texto or "")
            if m:
                return m.group(0)
        return None

    def _print_erro(self):
        destino = config.PASTA / "ml_erro.png"
        try:
            self._pagina.screenshot(path=str(destino), full_page=True)
            log.error("Print da tela salvo em %s para você conferir.", destino)
        except Exception:
            pass
