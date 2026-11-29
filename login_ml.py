"""Faz o login no Mercado Livre e salva a sessão em ml_sessao.json.

Rode NO SEU COMPUTADOR (precisa de tela):

    python login_ml.py

Um navegador vai abrir. Faça login normalmente (com código por e-mail/SMS
se pedir), entre no painel de afiliados e depois volte aqui e aperte Enter.

Para testar a geração de link com a janela visível:

    python login_ml.py --testar https://produto.mercadolivre.com.br/MLB-...
"""
import sys

import config


def fazer_login():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        navegador = pw.chromium.launch(headless=False)
        contexto = navegador.new_context(
            user_agent=config.USER_AGENT, locale="pt-BR", viewport={"width": 1280, "height": 900}
        )
        pagina = contexto.new_page()
        pagina.goto("https://www.mercadolivre.com.br/afiliados")
        print("\n1. Faça login no Mercado Livre na janela que abriu.")
        print("2. Confira se você consegue ver o painel de afiliados.")
        input("3. Depois volte aqui e aperte Enter para salvar a sessão... ")
        contexto.storage_state(path=str(config.ML_SESSAO))
        navegador.close()
    print(f"\nSessão salva em {config.ML_SESSAO}")
    print("Se o bot roda na VM, envie esse arquivo para a pasta do bot lá (veja o README).")


def testar(url):
    from mercadolivre import GeradorML

    with GeradorML(visivel=True) as ml:
        link = ml.gerar(url)
    print("\nLink gerado:", link or "NÃO FUNCIONOU (veja ml_erro.png)")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--testar":
        testar(sys.argv[2])
    else:
        fazer_login()
