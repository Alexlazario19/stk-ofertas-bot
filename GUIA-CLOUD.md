# Continuar o STK Ofertas Bot no Codex Cloud

## Estado do projeto

- A VPS é a única instância de produção e publica no canal.
- O repositório `Alexlazario19/stk-ofertas-bot` contém o código sincronizado com a VPS em 05/12/2026.
- O estado anterior do GitHub foi preservado na branch `backup/github-main-pre-vps-sync-2026-12-05`; diferenças que não estão na VPS ficaram guardadas para revisão futura.
- O timer da VPS é responsável pela execução automática. Um push no GitHub não atualiza a VPS.
- O timer atual usa systemd e está configurado para cada 5 minutos; `instalar.sh` é legado e não deve ser executado na VPS ativa.
- O workflow `.github/workflows/bot.yml` é manual. Não o execute enquanto o timer da VPS estiver ativo, para evitar publicações duplicadas.
- Este guia prepara o trabalho de desenvolvimento no Cloud; não migra nem desliga a instância da VPS.

## Preparar o ambiente Cloud

1. No ChatGPT/Codex para desktop ou web, abra uma nova tarefa e escolha **Work in → Cloud**.
2. Abra **Select environment → Create environment**. Se solicitado, conecte a conta GitHub que tem acesso ao repositório.
3. Selecione `Alexlazario19/stk-ofertas-bot` e peça que o ambiente instale as dependências com `pip install -r requirements.txt`.
4. Revise o relatório e a configuração. Publique o ambiente; depois escolha **Start a new task** usando esse ambiente.
5. Para continuar de outro dispositivo, abra a tarefa Cloud ou selecione o ambiente publicado na sua conta. Uma tarefa nova tem seu próprio espaço de trabalho; salve mudanças importantes no GitHub.

Consulte o fluxo oficial atualizado em [Using Codex Cloud](https://help.openai.com/en/articles/20001545-using-codex-cloud) e [Cloud environments](https://learn.chatgpt.com/docs/environments/cloud-environments). Os nomes dos botões podem mudar.

## Segurança e operação

- Para editar e revisar código, o Cloud não precisa do `.env` real nem do `ml_sessao.json`. Não os anexe, não os copie para o repositório e não cole valores de credenciais no chat.
- `.env.example` é apenas o modelo dos nomes das variáveis; ele não deve conter valores reais.
- A sessão do Mercado Livre é privada e pode ser refeita no navegador quando necessário. Não a use como arquivo de migração.
- Não execute `python bot.py`, não use o botão manual do workflow e não faça publicação de teste no canal durante o trabalho no Cloud.
- Faça alterações em uma branch e revise o diff antes de abrir/mesclar um PR. O Cloud não deve fazer deploy na VPS automaticamente.
- Se uma tarefa realmente precisar falar com um serviço externo, configure somente o segredo necessário no mecanismo seguro do ambiente. Nunca use o `.env` de produção para testes.

## Preferências do canal para tarefas futuras

- Nicho: PC, componentes, eletrônicos, setup gamer, jogos, cadeiras gamer/ergonômicas, automação residencial/Alexa, TVs, celulares e áudio, incluindo soundbars.
- Bloquear eletrodomésticos de cozinha e produtos fora do nicho.
- Não publicar oferta sem foto original do anúncio. Se não conseguir obter uma foto válida da loja, descartar a oferta; não usar artes de canais de terceiros.
- Identificar a loja na descrição, manter deduplicação e evitar chamadas de urgência ou descontos não confirmados.
- A frequência e os filtros da produção devem ser conferidos na configuração atual da VPS antes de alterá-los.

## Prompt para iniciar a primeira tarefa

> Continue o projeto STK Ofertas Bot neste repositório. Leia primeiro `README.md` e `GUIA-CLOUD.md`. A VPS é a produção e o GitHub espelha o código sincronizado em 05/12/2026. Faça mudanças de código em branch e apresente o diff para revisão. Não inicie o bot, não acione o workflow manual, não publique no Telegram e não implante na VPS. Não abra nem copie `.env` ou `ml_sessao.json`. Preserve as regras de nicho, foto original obrigatória, identificação da loja e deduplicação descritas no guia. Se uma alteração depender de configuração da VPS, mostre exatamente o que precisa ser conferido antes de propor deploy.
