# Demonstração do agente de atendimento — TP5

O código do agente está em [`agents/customer_service_agent.py`](../agents/customer_service_agent.py). Ele usa `Agent`, `@function_tool`, `ModelSettings`, `Runner.run` e `SQLiteSession` do OpenAI Agents SDK.

## Memória persistente (`SQLiteSession`)

O histórico de conversas é armazenado em `data/agent_memory.sqlite3` (ou no caminho definido por `ECOMSHIELD_AGENT_DB` / `--memory-db`). Reutilizar o mesmo `--conversation-id` em execuções diferentes (fechando e reabrindo o programa) preserva todas as mensagens e permite ao agente recuperar o contexto anterior.

Flags úteis para demonstrar a persistência:
- `--conversation-id <id>`: identifica a conversa no SQLite.
- `--interactive` (`-i`): inicia um chat em loop até digitar `sair`/`exit`, exibindo quantos itens já existem no histórico carregado.
- `--show-history`: imprime os itens salvos no `SQLiteSession` para aquele `--conversation-id`.

## Ferramentas `@function_tool` e modelos Pydantic

As ferramentas utilizam modelos Pydantic tipados e chamam a API FastAPI local via `requests` com autenticação Bearer JWT. Pedidos e FAQ abaixo usam a API `ecomshield.main`; classificação e reembolsos estão disponíveis na API principal `src.main`:

| Ferramenta (`@function_tool`) | Modelo Pydantic de entrada | Endpoint FastAPI chamado | Função |
| --- | --- | --- | --- |
| `classify_customer_intent` | `IntentClassificationInput(text)` | `POST /classify` | Classifica a intenção da mensagem do cliente |
| `lookup_order_status` | `OrderLookupInput(order_reference)` | `GET /orders/{order_reference}` | Consulta um pedido específico do cliente autenticado (com validação `^[A-Za-z0-9_-]+$`) |
| `list_customer_orders` | `OrderHistoryInput(limit)` | `GET /orders` | Lista o histórico recente de pedidos do cliente autenticado |
| `lookup_faq_by_category` | `FaqLookupInput(category)` | `GET /faq?category=...` | Recupera respostas oficiais de FAQ (`entrega`, `reembolso`, `pagamento`, `pedido`, `conta`) |
| `lookup_refund_status` | `RefundLookupInput(refund_id)` | `GET /refunds/{refund_id}` | Consulta reembolso na API principal, usando o JWT do usuário |

Na versão atual, `classify_customer_intent` envia a mensagem original a
`POST /classify` e também a `gpt-4.1-mini` via API OpenAI. O resultado principal
é `intent`, identificado por `method: openai_multilingual`; `local_reference`
é apenas a saída do modelo antigo em inglês. A probabilidade dessa referência
não é uma confiança do classificador multilíngue. Se a API local falhar, a
ferramenta retorna o erro; se o modelo multilíngue falhar, retorna
`multilingual_classifier_unavailable` e não promove a referência a resultado.
Esse fluxo transmite o texto à OpenAI e adiciona custo e latência. Os dados
devem ser tratados conforme a política de privacidade do sistema.

## Controle de comportamento (`tool_use_behavior` e `tool_choice`)

O agente disponibiliza seis modos (`--mode`) para demonstrar cada configuração isoladamente e em conjunto:

| Modo (`--mode`) | `tool_use_behavior` | `model_settings.tool_choice` | Comportamento observado |
| --- | --- | --- | --- |
| `default` | `"run_llm_again"` (padrão) | `None` (`auto`) | **Sem** `stop_on_first_tool` e **sem** `tool_choice`: o modelo decide se precisa de ferramenta; se chamar alguma, recebe o retorno e faz uma nova rodada para responder em português. Em um reteste real, até a saudação `"Olá!"` acionou classificação; a escolha pode variar. |
| `stop-first` | `"stop_on_first_tool"` | `None` (`auto`) | **Com** `stop_on_first_tool` e **sem** `tool_choice`: o modelo continua livre para escolher se chama ferramenta; caso chame, o ciclo encerra imediatamente devolvendo o retorno bruto da ferramenta. Caso não chame (saudação), responde em texto. |
| `classify-once` *(item a)* | `"stop_on_first_tool"` | `"classify_customer_intent"` | Força a ferramenta e encerra o ciclo do agente após seu retorno. A ferramenta faz uma chamada própria ao modelo multilíngue, além da chamada inicial do agente. |
| `force-classify` *(item b)* | `"run_llm_again"` | `"classify_customer_intent"` | **Sem** `stop_on_first_tool` e **com** `tool_choice`: obriga a execução de `classify_customer_intent` na 1ª rodada (mesmo em mensagens curtas); como `reset_tool_choice=True` é o padrão do SDK, o modelo recebe o JSON e gera uma resposta natural em português na 2ª rodada. |
| `force-order-lookup` *(item b)* | `"run_llm_again"` | `"lookup_order_status"` | **Sem** `stop_on_first_tool` e **com** `tool_choice`: obriga a consulta do pedido por referência via `GET /orders/{reference}` e, em seguida, o modelo redige a resposta em português com os dados retornados. |
| `force-faq` *(item b)* | `"run_llm_again"` | `"lookup_faq_by_category"` | **Sem** `stop_on_first_tool` e **com** `tool_choice`: obriga a consulta ao FAQ por categoria via `GET /faq` e, em seguida, o modelo sintetiza a resposta para o cliente. |
| `force-refund-lookup` | `"stop_on_first_tool"` | `"lookup_refund_status"` | Força a consulta de reembolso da API principal e retorna a resposta da ferramenta. |

Para usar o agente com a API principal, inicie `uvicorn src.main:app --reload`,
configure o banco e JWT conforme o README, e forneça um token dessa mesma API.
As rotas `/orders` e `/faq` da API acadêmica não existem na API principal;
use `--mode force-refund-lookup 'Verifique o reembolso 1.'` para a ferramenta
de reembolso. A API acadêmica pode continuar sendo usada conforme os passos abaixo.

### Diferença resumida (com vs. sem cada configuração)

1. **Com vs. sem `tool_use_behavior="stop_on_first_tool"`:**
   - **Sem (`run_llm_again`):** após executar uma ferramenta, o SDK devolve o `function_call_output` ao modelo para gerar uma resposta amigável ao usuário (2+ chamadas ao LLM).
   - **Com (`stop_on_first_tool`):** o loop do `Runner` termina após a primeira ferramenta e `result.final_output` é sua saída. O `Runner` faz uma chamada inicial ao modelo, mas a ferramenta de classificação faz outra chamada própria à OpenAI; portanto não é uma única chamada total.
2. **Com vs. sem `ModelSettings(tool_choice="<nome>")`:**
   - **Sem (`None`/`auto`):** o modelo pode ignorar ferramentas (ex.: em saudações) ou escolher outra ferramenta disponível.
   - **Com (`"<nome_da_ferramenta>"`):** a API força o modelo a invocar exatamente aquela ferramenta na primeira rodada. Com `reset_tool_choice=True` (padrão do `Agent`), o SDK limpa `tool_choice` após a execução da ferramenta para evitar loop infinito quando `tool_use_behavior="run_llm_again"`.

## Como executar localmente

Para a apresentação, reserve uma chave válida da API OpenAI e teste o fluxo
antes do horário: as verificações automatizadas usam modelo simulado e não
substituem uma demonstração com o serviço real. Não registre a chave no ZIP.

1. Em um terminal, inicie a API (usando SQLite local ou PostgreSQL acessível):

```bash
DATABASE_URL=sqlite:///./ecomshield.db PYTHONPATH=src .venv/bin/uvicorn ecomshield.main:app --reload
```

2. Em outro terminal, registre um usuário de teste, crie um pedido e obtenha o JWT em `/auth/token`:

```bash
curl -s -X POST http://127.0.0.1:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"cliente@example.com","password":"SenhaForte123!"}'

export ECOMSHIELD_API_TOKEN="$(curl -s -X POST http://127.0.0.1:8000/auth/token \
  -d 'username=cliente@example.com&password=SenhaForte123!' | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')"

curl -s -X POST http://127.0.0.1:8000/orders \
  -H "Authorization: Bearer $ECOMSHIELD_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"reference":"PED-001","description":"Teclado Mecânico"}'
```

3. Configure uma chave real em `OPENAI_API_KEY` e teste a persistência fechando e reabrindo o processo:

```bash
export OPENAI_API_KEY='sk-...'

# Processo 1 (salva contexto)
.venv/bin/python agents/customer_service_agent.py --conversation-id tp5-demo \
  "Olá, meu nome é Lúcia. Meu pedido é o PED-001."

# Processo 2 (novo processo com o mesmo ID: lembra do nome e do pedido)
.venv/bin/python agents/customer_service_agent.py --conversation-id tp5-demo \
  "Qual é o meu nome e o status do meu pedido?"

# Ou no modo interativo (-i), fechando com 'sair' e reabrindo com o mesmo --conversation-id:
.venv/bin/python agents/customer_service_agent.py --conversation-id tp5-demo -i

# Inspecionar itens salvos no SQLiteSession:
.venv/bin/python agents/customer_service_agent.py --conversation-id tp5-demo --show-history
```

4. Compare `tool_use_behavior` e `tool_choice`:

```bash
# (a) Encerramento automático após classificação
.venv/bin/python agents/customer_service_agent.py --mode classify-once \
  "Quero pedir reembolso do meu pedido."

# (b) Forçando ferramentas específicas com resposta em linguagem natural
.venv/bin/python agents/customer_service_agent.py --mode force-order-lookup \
  "Verifique o pedido PED-001."
.venv/bin/python agents/customer_service_agent.py --mode force-faq \
  "Qual o prazo de reembolso?"

# Comparativo automático lado a lado:
.venv/bin/python agents/customer_service_agent.py --compare-behaviors \
  "Olá, meu pedido atrasou!"
```

## Verificações observadas

### Suíte automatizada (API + Agente)

Em 11/12/2026, com Python 3.12 em ambiente isolado, a execução abaixo retornou
`12 passed in 22.00s`. Os testes usam modelo simulado e não substituem a
demonstração real registrada adiante:

```text
python -m pytest -q tests/test_agent.py tests/test_ecomshield_api.py tests/test_tp5_integration.py
12 passed in 22.00s
```

Na mesma data, `tests/test_protecoes_locais.py` e `tests/test_security.py`
retornaram `27 passed in 9.53s`.

Os testes em `tests/test_ecomshield_api.py` e `tests/test_agent.py` verificam sem necessidade de chave externa:
- Persistência do `SQLiteSession` ao encerrar e instanciar nova sessão com o mesmo `conversation_id`, além do isolamento entre IDs distintos.
- Validação Pydantic de todos os inputs (`IntentClassificationInput`, `OrderLookupInput` com proteção contra path traversal, `OrderHistoryInput`, `FaqLookupInput`).
- Chamadas reais via `requests` aos endpoints FastAPI `/classify`, `/orders/{reference}`, `/orders` e `/faq` com isolamento BOLA/JWT.
- Execução do `Runner.run` confirmando a diferença entre `stop_on_first_tool` (1 chamada ao modelo, saída bruta da ferramenta) e `run_llm_again` + `ModelSettings(tool_choice=...)` (2 chamadas ao modelo, `reset_tool_choice=True`, resposta final em texto).

### Demonstração real histórica em 04/12/2026

Com a API local e uma conta de teste, cada comando iniciou um novo processo do agente, usando um banco SQLite local. Saídas observadas:

| Modo e conversa | Entrada | Saída observada |
| --- | --- | --- |
| `default`, `tp5-memoria-v2` | Meu nome é Lúcia. Guarde meu nome para a próxima mensagem. | Prazer, Lúcia! Vou considerar seu nome na próxima mensagem. |
| `default`, mesmo ID e novo processo | Qual é meu nome? | Lúcia. |
| `classify-once` | Meu pedido ainda não chegou. | `{"intent":"pay","probability":0.045101069989442376}` |
| `force-order-lookup` *(com `stop_on_first_tool` na versão anterior)* | Verifique o pedido PED-001. | `{"reference":"PED-001","description":"Pedido de demonstração","id":1,"status":"created"}` |

A classificação de `pay` apresenta baixa confiança porque o modelo TF-IDF + Regressão Logística foi treinado no corpus Bitext em inglês.

### Reteste de memória em 11/12/2026

Com uma chave configurada no ambiente e um banco SQLite temporário, foram
executados dois processos independentes com o mesmo ID de conversa:

| Processo | Mensagem | Resposta observada |
| --- | --- | --- |
| 1 | Meu nome é Lúcia. Guarde meu nome para a próxima mensagem. | Entendi, Lúcia. Vou usar seu nome nesta conversa. |
| 2 | Qual é meu nome? | Lúcia. |

O segundo processo recuperou o contexto persistido. Esta verificação cobre a
memória; não é uma nova demonstração das ferramentas ou de classificação.

### Reteste histórico das ferramentas em 11/12/2026

Com a API principal em SQLite temporário, conta e reembolso fictícios, e chave
válida configurada no ambiente, o `Runner` foi executado com modelo real:

| Modo | Entrada | Resultado observado |
| --- | --- | --- |
| `classify-once` | `Where is my order?` | Chamou `classify_customer_intent`, fez uma chamada ao modelo e retornou `track_order` com probabilidade aproximada de 0,386. |
| `force-classify` | `Where is my order?` | Chamou a mesma ferramenta, fez duas chamadas ao modelo e respondeu em português pedindo a referência do pedido. |
| `force-refund-lookup` | Consulta ao reembolso fictício de ID 1 | Chamou `lookup_refund_status`, fez uma chamada ao modelo e retornou o registro com status `pending`. |

O primeiro modo encerra após o retorno da ferramenta; o segundo retorna ao
modelo para formular a resposta. Os endpoints `/classify` e `/refunds/1`
retornaram HTTP `200`. Esse exemplo em inglês não comprova desempenho em
português; a limitação registrada acima permanece.

### Reteste exploratório em português em 11/12/2026

Com o modo `classify-once`, modelo real e API principal local, as três chamadas
à ferramenta `classify_customer_intent` receberam HTTP `200` e retornaram:

| Mensagem | Intenção retornada | Probabilidade |
| --- | --- | --- |
| Onde está meu pedido? Quero acompanhar a entrega. | `pay` | 0,0451 |
| Quero solicitar o reembolso da minha compra. | `pay` | 0,0451 |
| Como faço para cancelar meu pedido? | `pay` | 0,0451 |

As três mensagens descrevem intenções diferentes, mas receberam `pay` com
baixa confiança. Este pequeno teste confirma o funcionamento da chamada, não
a qualidade da classificação em português; os resultados não são adequados
para decisões automáticas de atendimento. O modelo foi treinado em inglês.

### Ajuste e novo teste em português

Após o teste acima, as instruções do agente foram ajustadas para traduzir a
mensagem ao inglês antes de chamar `classify_customer_intent`, preservando a
intenção e mantendo a resposta ao cliente em português. Em nova execução real
com a API local e `classify-once`, os mesmos exemplos produziram:

| Mensagem | Intenção retornada | Probabilidade |
| --- | --- | --- |
| Onde está meu pedido? Quero acompanhar a entrega. | `track_order` | 0,3508 |
| Quero solicitar o reembolso da minha compra. | `request_refund` | 0,9199 |
| Como faço para cancelar meu pedido? | `cancel_order` | 0,4630 |

Os três resultados correspondem às intenções esperadas nesses exemplos. A
tradução é feita pelo modelo de linguagem conforme instrução e pode variar ou
falhar; o endpoint `/classify` chamado diretamente continua usando o modelo
treinado em inglês, sem tradução. A amostra não estabelece precisão geral nem
justifica decisões automáticas sem validação mais ampla em dados portugueses.

### Amostra exploratória adicional em português — 11/12/2026

Com modelo real, API local e `classify-once`, foram testadas 12 frases novas.
O rótulo esperado foi definido manualmente para esta amostra; algumas intenções
podem ser ambíguas. As probabilidades abaixo pertencem ao classificador após a
tradução, não medem a confiabilidade da tradução nem são garantia de acerto.

| Mensagem | Esperado | Obtido | Probabilidade |
| --- | --- | --- | ---: |
| Quanto custa o frete para minha cidade? | `shipping_costs` | `shipping_costs` | 0,907 |
| Quando minha encomenda vai chegar? | `delivery_time` | `track_order` | 0,367 |
| O produto veio quebrado, o que faço? | `damaged_delivery` | `damaged_delivery` | 0,204 |
| Ainda não recebi meu dinheiro de volta, qual o status do reembolso? | `refund_status` | `refund_policy` | 0,287 |
| Quero devolver um produto que comprei. | `return_product` | `return_product` | 0,769 |
| Quais são as formas de pagamento aceitas? | `payment_methods` | `payment_methods` | 0,976 |
| Esqueci minha senha e preciso recuperá-la. | `recover_password` | `recover_password` | 0,993 |
| Preciso da segunda via da nota fiscal. | `request_invoice` | `request_invoice` | 0,645 |
| Quero falar com um atendente humano. | `human_agent` | `human_agent` | 0,988 |
| Qual o horário de funcionamento da loja? | `store_opening_hours` | `store_opening_hours` | 0,931 |
| Recebi um produto diferente do que comprei. | `wrong_item` | `product_issue` | 0,568 |
| Quais pedidos eu já fiz anteriormente? | `order_history` | `exchange_product` | 0,159 |

Foram 8 correspondências exatas entre 12 rótulos esperados. É uma amostra pequena,
criada para diagnóstico, sem anotação independente e sujeita à variação da
tradução; não é estimativa de qualidade operacional nem validação independente.
O erro com probabilidade 0,568 também mostra que um score alto não garante acerto.

### Ajuste adicional de tradução e reteste

As instruções passaram a pedir expressões mais explícitas em inglês para prazo
de entrega, status de reembolso, histórico de pedidos e item errado, somente
quando correspondem à intenção do cliente. Uma execução real retornou 9 de 12
correspondências no conjunto anterior (contra 8 de 12 na execução anterior) e
5 de 8 em frases adicionais. Após outro ajuste das instruções, as mesmas oito
frases adicionais foram repetidas: 6 de 8 coincidiram com o rótulo esperado.

No último reteste, prazo de entrega, status de reembolso, histórico de pedidos,
rastreio, problema de pagamento e encerramento de conta coincidiram com os
rótulos esperados. Item errado foi classificado como `store_location` e
disponibilidade online como `availability`. Os rótulos foram atribuídos para
exploração e podem admitir interpretações próximas. As frases e categorias já
haviam influenciado o ajuste; não são teste independente. A tradução pode variar
entre execuções e os resultados não comprovam melhoria estatística ou qualidade
em produção. Os testes automatizados do agente e da integração passaram: 9 testes.

### Comparação pareada com 24 mensagens novas

Em 11/12/2026, uma amostra fictícia com 24 mensagens e 12 intenções esperadas
(duas por intenção) foi definida antes da execução. Para cada mensagem, foram
executadas as instruções de tradução anteriores e as instruções ajustadas, com
o mesmo modelo, classificador e API local. A comparação anterior já usava
tradução; não é uma comparação com o texto português diretamente no modelo.

| Resultado | Tradução anterior | Tradução ajustada |
| --- | ---: | ---: |
| Correspondência exata com o rótulo esperado | 14/24 (58,3%) | 18/24 (75,0%) |

Em 13 casos ambas coincidiram, em cinco somente a ajustada, em um somente a
anterior e em cinco nenhuma coincidiu. Entre as seis divergências finais, duas
mensagens sobre disponibilidade online retornaram a categoria mais geral
`availability`, que pode ser útil, mas não é igual ao rótulo específico. Outras
divergências incluíram prazo de entrega, histórico de pedidos e item errado.

É uma amostra pequena, elaborada e rotulada pelo mesmo avaliador após os ajustes;
algumas mensagens admitem rótulos próximos, a tradução pode variar e não houve
anotação independente. Portanto o resultado sugere melhora nesta execução, mas
não comprova precisão operacional nem generalização. O endpoint `/classify`
direto continua sem tradução. Os casos e resultados estão em
`output/tp5_atualizado/avaliacao_ptbr_exploratoria.json`; o procedimento está em
`scripts/evaluate_agent_ptbr_smoke.py` e exige instância local descartável.

### Avaliação de outra orientação de tradução

Foi testada uma instrução candidata que enfatizava vocabulário inglês usado no
treino do classificador, em 20 frases adicionais com rótulos definidos antes
da execução. Tanto a orientação anterior quanto a candidata coincidiram com
10 dos 20 rótulos. Ambas coincidiram em nove casos e divergiram em outros nove;
em um caso apenas a anterior coincidiu e em um apenas a candidata coincidiu.
Os rótulos não foram revisados independentemente e algumas intenções são
próximas. O resultado não demonstra melhoria agregada; por isso a instrução
candidata não foi mantida no agente. Os resultados completos estão em
`output/tp5_atualizado/avaliacao_ptbr_v2.json` e a comparação é reproduzível
com `scripts/evaluate_agent_ptbr_v2.py` em API local descartável.

### Experimento com classificador multilíngue

Como alternativa experimental, `gpt-4.1-mini` recebeu diretamente mensagens
fictícias em português e escolheu um dos 46 rótulos do classificador existente
por saída estruturada. Nas duas amostras exploratórias anteriores, com 44
mensagens e 15 rótulos esperados distintos, a solução anterior coincidiu com
28 rótulos (63,6%) e a alternativa com 44 (100%). As duas coincidiram em 28
casos e somente a alternativa nos outros 16; não houve falhas de chamada.
Para os primeiros 24 casos, a referência é a tradução ajustada; para os 20
seguintes, a versão anterior à instrução candidata descartada.

As frases e os rótulos foram criados pelo próprio avaliador após ajustes e não
revisados independentemente. São fictícios, cobrem apenas parte das 46 classes
e podem admitir mais de um rótulo. O resultado indica potencial nesta amostra,
não precisão operacional. A alternativa pode variar, incorre em custo e envia
as mensagens à API OpenAI. Depois do experimento, a alternativa foi integrada
à ferramenta do agente. Procedimento e dados do experimento:
`scripts/evaluate_agent_ptbr_multilingual.py` e
`output/tp5_atualizado/avaliacao_ptbr_multilingue.json`.

### Verificação da integração multilíngue

Após a integração, com API local e modelo real, o modo `classify-once`
retornou `wrong_item` para “A loja enviou um produto diferente do que pedi” e
`order_history` para “Mostre minhas compras anteriores”. O modo `force-classify`
retornou `refund_status` para uma pergunta sobre andamento de reembolso e
respondeu pedindo o número do reembolso. O resultado anterior do modelo local
constou apenas em `local_reference`. São exemplos de funcionamento, não uma
validação independente. A suíte selecionada passou: 39 testes.

### Demonstração integrada em processos separados

Em 11/12/2026, com API local, SQLite temporário, chave válida e dados fictícios,
seis cenários foram executados com o modelo real. A evidência redigida está em
`output/tp5_atualizado/demonstracao_integrada_agente.json` e pode ser reproduzida
com `scripts/demonstrate_integrated_flow.py` em uma API local descartável.

No primeiro processo, a cliente fictícia Lúcia informou que seu pedido não
chegou: o modo padrão chamou `classify_customer_intent`, retornou `track_order`
e pediu a referência do pedido. Em um segundo processo, com o mesmo ID SQLite,
o modo `force-classify` classificou novamente e respondeu “Seu nome é Lúcia”,
mostrando memória, classificação e resposta na mesma conversa.

Com a mensagem de reembolso, `classify-once` chamou a ferramenta e devolveu
`request_refund` como JSON após uma rodada do `Runner`; `force-classify` chamou
a mesma ferramenta e devolveu uma resposta natural após duas rodadas do `Runner`.
Para “Olá!”, o modo padrão fez duas rodadas e respondeu naturalmente; o modo
`stop-first` fez uma rodada e retornou a saída da ferramenta. Nesta execução,
ambos chamaram classificação mesmo para a saudação, embora a escolha em modo
automático possa variar. As contagens são do `Runner` externo: a ferramenta de
classificação faz uma chamada adicional ao modelo multilíngue.

### Teste integrado com 100 mensagens fictícias

Em 11/12/2026, o modo `classify-once` do agente integrado foi executado com
100 mensagens fictícias em português, cinco para cada uma de 20 intenções.
Os rótulos esperados foram definidos pelo autor antes da execução. O teste usou
API e banco SQLite locais descartáveis e o modelo real `gpt-4.1-mini`; todas as
100 respostas indicaram `method: openai_multilingual`, sem falha registrada.
Houve 98 correspondências exatas com os rótulos esperados.

| Mensagem | Esperado | Retornado |
| --- | --- | --- |
| Pode localizar a compra que fiz ontem? | `track_order` | `order_history` |
| Preciso interromper um pedido recém-feito. | `cancel_order` | `change_order` |

As duas frases admitem alguma ambiguidade. O modelo local antigo, recebendo o
texto que o agente enviou à API, coincidiu com um dos 100 rótulos; essa não é
uma comparação com o fluxo anterior de tradução. Nenhuma mensagem é idêntica
às 44 do experimento anterior, mas são exemplos criados pelo mesmo avaliador,
depois dos ajustes, e não foram rotulados independentemente. A amostra é
balanceada artificialmente, cobre 20 das 46 intenções e não representa dados
reais nem estabelece precisão operacional. Os resultados podem variar em novas
execuções; o teste integral está em `output/tp5_atualizado/avaliacao_ptbr_100.json`
e o procedimento em `scripts/evaluate_integrated_agent_100.py`.

### Reteste de intenções próximas

Após o teste de 100 frases, a instrução do classificador foi ajustada para
distinguir consulta a um pedido específico de histórico, e interrupção de um
pedido de alteração de detalhes. No reteste, as duas mensagens divergentes
retornaram os rótulos esperados: `track_order` e `cancel_order`.

Foram testadas 20 frases fictícias: essas duas e outras 18 distribuídas entre
rastreamento, histórico, cancelamento, alteração e prazo de entrega. Todas
coincidiram com os rótulos definidos pelo avaliador; não houve falhas de chamada.
Como o ajuste e a amostra foram direcionados aos casos anteriores, sem revisão
independente, o resultado não é estimativa de precisão geral nem demonstra que
frases ambíguas terão sempre a mesma interpretação. A classificação não
autoriza nem executa cancelamentos. Dados e procedimento estão em
`output/tp5_atualizado/avaliacao_ptbr_casos_proximos.json` e
`scripts/evaluate_intent_edges.py`.

### Reteste pareado das mesmas 100 mensagens

Depois do ajuste, o agente integrado foi executado novamente com as mesmas 100
mensagens fictícias e os mesmos rótulos. O teste anterior coincidiu em 98/100;
o reteste coincidiu em 100/100, sem falhas de chamada. Comparando cada caso,
98 continuaram coincidindo e os dois anteriormente divergentes passaram a
coincidir; nenhum dos anteriores deixou de coincidir nesta execução.

O reteste usa os mesmos exemplos que motivaram o ajuste, não uma amostra
independente. As mensagens são fictícias, não foram rotuladas por avaliadores
independentes e cobrem 20 das 46 categorias. O resultado não estabelece
precisão geral nem garante ausência de regressões em outras mensagens; o modelo
de linguagem pode produzir resultados diferentes em novas execuções. Os dados
estão em `output/tp5_atualizado/avaliacao_ptbr_100_reteste.json`.

### Integração com a API principal em 10/12/2026

A API `src.main` foi iniciada com SQLite temporário e carregou o modelo no
startup. Com uma conta de demonstração, `POST /classify` retornou `track_order`
para “Where is my order?” com probabilidade aproximada de 0,386. Uma solicitação
de reembolso de demonstração foi criada e `force-refund-lookup` retornou seu
status `pending`. Os dados eram fictícios; isso não demonstra desempenho em
português nem qualidade para produção.
