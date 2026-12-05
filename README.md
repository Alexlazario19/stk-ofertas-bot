# STK Ofertas Bot

Bot de ofertas para o canal STK OFERTAS, com publicações de lojas afiliadas e produtos do nicho de tecnologia e setup.

## Fonte de verdade e produção

- A VPS é a única instância de produção. Ela executa o bot pelo timer `stk-ofertas-bot.timer`.
- A configuração systemd verificada está em `deploy/systemd/`; o timer está programado para cada 5 minutos.
- Este repositório foi sincronizado com o código da VPS em 05/12/2026. Enviar código ao GitHub não faz deploy.
- `.github/workflows/bot.yml` permanece manual. Não acione esse workflow enquanto o timer da VPS estiver ativo, pois os dois podem publicar no mesmo canal.
- `instalar.sh` é um instalador antigo com cron e não representa a produção atual; não o execute na VPS ativa.
- Para preparar o ambiente de desenvolvimento e continuar em outros dispositivos, siga [GUIA-CLOUD.md](GUIA-CLOUD.md).

## Escopo do canal

O foco é PC, componentes, eletrônicos, setup gamer, jogos, cadeiras gamer e ergonômicas, automação residencial/Alexa, TVs, celulares e áudio, incluindo soundbars. Eletrodomésticos de cozinha e itens fora do nicho devem ser filtrados.

As ofertas publicadas precisam ter foto original válida do anúncio e identificar a loja na descrição. Não reutilize artes de canais de terceiros nem publique somente texto quando a imagem não puder ser obtida.

## Desenvolvimento local

Requisitos: Python 3 e as dependências listadas em `requirements.txt`.

1. Crie uma cópia local de `.env.example` chamada `.env`.
2. Preencha os valores de desenvolvimento no `.env` local, sem colocar credenciais no Git.
3. Instale as dependências com `pip install -r requirements.txt`.
4. Não inicie o publicador nem acione o workflow manual durante o desenvolvimento, a menos que a produção esteja pausada e o teste tenha sido combinado.

`.env`, `ml_sessao.json`, o banco SQLite, logs e ambientes virtuais são arquivos locais e ficam fora do controle de versão. O `.env.example` contém apenas a estrutura das configurações.

## Antes de alterar filtros ou publicar

Confira a configuração efetivamente usada pela VPS e compare-a com os defaults do código. Uma mudança no GitHub não altera a produção. Faça alterações em uma branch, revise o diff e confirme o efeito esperado antes de qualquer deploy.
