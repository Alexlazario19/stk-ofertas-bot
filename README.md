# Bot do STK OFERTAS

Bot do canal STK OFERTAS, executado automaticamente na **VPS** pelo agendador do sistema:

1. lê as ofertas mais recentes de canais públicos de promoção do Telegram;
2. descobre o produto por trás de cada link (inclusive encurtadores como `link.amazon` e `amzn.to`);
3. troca o link pelo **seu link de afiliado**;
4. reescreve a oferta no estilo do STK OFERTAS (chamada, título limpo, preço, desconto, cupom e assinatura própria) e posta no canal;
5. não repete ofertas e te avisa no privado do Telegram se algo der errado.

O GitHub Actions fica disponível apenas para execução manual; a VPS é o único agendamento automático. Amazon e AliExpress estão configurados. Shopee depende das credenciais e o Mercado Livre depende de sessão ativa do navegador.

---

## Configuração (Settings → Secrets and variables → Actions)

### Secrets (aba "Secrets")

| Nome | O que é |
|---|---|
| `TELEGRAM_TOKEN` | Token do bot (conversa com o @BotFather) |
| `TELEGRAM_CANAL` | ID do canal (`-1006073997413`) |
| `TELEGRAM_ADMIN_ID` | Seu ID, para receber avisos de erro |
| `DISCORD_WEBHOOK` | Opcional: webhook de um canal do Discord para receber as mesmas ofertas |
| `AMAZON_TAG` | Sua tag da Amazon (ex: `alexlazario19-20`) |
| `CANAIS_FONTE` | Canais públicos de onde puxar ofertas, separados por vírgula (ex: `canalA,canalB`) |
| `SHOPEE_APP_ID`, `SHOPEE_SECRET` | Opcional: Open API de afiliados da Shopee |
| `ALI_APP_KEY`, `ALI_APP_SECRET`, `ALI_TRACKING_ID` | Opcional: API de afiliados da AliExpress |

### Busca própria no AliExpress

Com as chaves do AliExpress cadastradas, o bot pesquisa dois temas principais do nicho por rodada e tenta uma busca mais ampla quando o termo específico não traz resultados. A aprovação combina histórico de preço observado ou cupom da API que represente economia mínima, avaliação de pelo menos 85% e 20 vendas. Para o histórico, exige pelo menos duas observações anteriores separadas por uma hora e queda real mínima de 7%; não confia no preço antigo anunciado pelo vendedor. O link de afiliado e a foto vêm da API.

### Cupons do AliExpress

O bot recolhe os cupons do AliExpress citados nos canais de origem. Só entram os códigos vistos em **2 ou mais canais** nas últimas 24h (cupons gerais da AliExpress; cupons exclusivos de um canal ficam de fora). Quando aparecem cupons novos, ele posta **"CUPONS ALIEXPRESS ATIVOS"** com uma arte própria, valor e compra mínima de cada cupom e o seu link de afiliado (no máximo a cada `CUPONS_INTERVALO_HORAS`, padrão 4h). As ofertas do AliExpress também mostram os cupons do dia e as moedas citadas.

### Variables (aba "Variables"), todas opcionais

| Nome | O que faz | Padrão |
|---|---|---|
| `MAX_POR_RODADA` | Quantas ofertas no máximo por conferência | 2 |
| `INTERVALO_POSTS` | Segundos entre uma postagem e outra | 20 |
| `ALI_DESCONTO_MIN` | Economia mínima real do histórico ou cupom da busca do AliExpress | 7% |
| `ALI_BUSCAS_POR_RODADA` | Temas pesquisados por rodada no AliExpress | 2 |
| `ALI_POR_RODADA` | Quantas ofertas da busca do AliExpress por conferência | 2 |
| `ALI_VENDAS_MIN` | Vendas mínimas do produto na busca do AliExpress | 20 |
| `SILENCIO_INICIO` / `SILENCIO_FIM` | Horário de silêncio (Brasília): 1 post por execução, só desconto alto, sem som | 0 / 7 |
| `NOITE_DESCONTO_MIN` | Desconto mínimo (%) para postar no horário de silêncio | 50 |
| `DATAS_EVENTO` | Datas extras de promoção (ex: `2027-07-08..2027-07-10` para o Prime Day). Black Friday até Cyber Monday, 11/11, 12/12 e 15/03 já estão inclusas | — |
| `SO_ELETRONICOS` | `1` posta só eletrônicos e parecidos; `0` posta tudo | 1 |

## Como usar

- **Ver o que o bot publicou**: conecte-se à VPS e rode `python bot.py --relatorio`.
- **Rodar manualmente**: aba **Actions** → "Bot de ofertas" → **Run workflow**. Use apenas se o serviço da VPS estiver pausado, para evitar duas execuções ao mesmo tempo.
- **Ver o que o bot publicou e filtrou**: no terminal da VPS, rode `python bot.py --relatorio` (últimos 7 e 30 dias; novos registros começam após esta versão).
- **Pausar o bot automático**: pare o timer `stk-ofertas-bot.timer` na VPS.
- **Adicionar/remover canais de origem**: edite o secret `CANAIS_FONTE`.

## Avisos importantes

- O GitHub pode atrasar as rodadas agendadas alguns minutos em horários de pico. É normal.
- Em repositórios públicos, o GitHub **desliga o agendamento depois de 60 dias sem nenhuma alteração no repositório**. Ele manda um e-mail antes. Basta clicar em "Enable workflow" na aba Actions (ou fazer qualquer alteração no repositório).
- Os registros das rodadas são públicos, mas não mostram token, tag nem os canais de origem.
- O bot não usa as fotos dos canais de origem. Ele tenta pegar a foto e o título na própria Amazon e, se a Amazon bloquear, usa a prévia do link do produto.

## Rodar no seu computador (opcional)

```
pip install -r requirements.txt
cp .env.example .env     # e preencha
python bot.py --verificar
python bot.py --teste     # simula sem postar
python bot.py
```

## Arquivos

| Arquivo | Função |
|---|---|
| `bot.py` | Rodada principal |
| `fontes.py` | Lê os canais do Telegram (e feeds RSS, se houver) |
| `lojas.py` | Reconhece a loja e gera os links de afiliado |
| `telegram_api.py` | Formato das mensagens e envio |
| `banco.py` | Memória de ofertas, histórico de preços do AliExpress e relatório de publicações |
| `mercadolivre.py`, `login_ml.py` | Mercado Livre via navegador (só no seu PC) |
| `.github/workflows/bot.yml` | Agendamento no GitHub |
| `testes.py` | Testes (`python testes.py`) |

