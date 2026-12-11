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

## Controle de comportamento (`tool_use_behavior` e `tool_choice`)

O agente disponibiliza seis modos (`--mode`) para demonstrar cada configuração isoladamente e em conjunto:

| Modo (`--mode`) | `tool_use_behavior` | `model_settings.tool_choice` | Comportamento observado |
| --- | --- | --- | --- |
| `default` | `"run_llm_again"` (padrão) | `None` (`auto`) | **Sem** `stop_on_first_tool` e **sem** `tool_choice`: o modelo decide se precisa de ferramenta; se chamar alguma, recebe o retorno e faz uma nova rodada para responder em português. Em saudações simples (ex.: `"Olá!"`), responde sem chamar ferramentas. |
| `stop-first` | `"stop_on_first_tool"` | `None` (`auto`) | **Com** `stop_on_first_tool` e **sem** `tool_choice`: o modelo continua livre para escolher se chama ferramenta; caso chame, o ciclo encerra imediatamente devolvendo o retorno bruto da ferramenta. Caso não chame (saudação), responde em texto. |
| `classify-once` *(item a)* | `"stop_on_first_tool"` | `"classify_customer_intent"` | **Com** ambas as configurações: garante que `classify_customer_intent` seja executada na 1ª rodada e encerra o ciclo automaticamente logo após a ferramenta, retornando o JSON bruto da classificação sem segunda chamada ao LLM. |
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
   - **Com (`stop_on_first_tool`):** o loop do `Runner` termina imediatamente após a primeira chamada de ferramenta e `result.final_output` passa a ser exatamente a string retornada pela ferramenta (1 chamada ao LLM), reduzindo latência e custo quando se deseja apenas a saída estruturada (ex.: triagem/classificação).
2. **Com vs. sem `ModelSettings(tool_choice="<nome>")`:**
   - **Sem (`None`/`auto`):** o modelo pode ignorar ferramentas (ex.: em saudações) ou escolher outra ferramenta disponível.
   - **Com (`"<nome_da_ferramenta>"`):** a API força o modelo a invocar exatamente aquela ferramenta na primeira rodada. Com `reset_tool_choice=True` (padrão do `Agent`), o SDK limpa `tool_choice` após a execução da ferramenta para evitar loop infinito quando `tool_use_behavior="run_llm_again"`.

## Como executar localmente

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

Os testes em `tests/test_ecomshield_api.py` e `tests/test_agent.py` verificam sem necessidade de chave externa:
- Persistência do `SQLiteSession` ao encerrar e instanciar nova sessão com o mesmo `conversation_id`, além do isolamento entre IDs distintos.
- Validação Pydantic de todos os inputs (`IntentClassificationInput`, `OrderLookupInput` com proteção contra path traversal, `OrderHistoryInput`, `FaqLookupInput`).
- Chamadas reais via `requests` aos endpoints FastAPI `/classify`, `/orders/{reference}`, `/orders` e `/faq` com isolamento BOLA/JWT.
- Execução do `Runner.run` confirmando a diferença entre `stop_on_first_tool` (1 chamada ao modelo, saída bruta da ferramenta) e `run_llm_again` + `ModelSettings(tool_choice=...)` (2 chamadas ao modelo, `reset_tool_choice=True`, resposta final em texto).

### Demonstração real em 04/12/2026

Com a API local e uma conta de teste, cada comando iniciou um novo processo do agente, usando um banco SQLite local. Saídas observadas:

| Modo e conversa | Entrada | Saída observada |
| --- | --- | --- |
| `default`, `tp5-memoria-v2` | Meu nome é Lúcia. Guarde meu nome para a próxima mensagem. | Prazer, Lúcia! Vou considerar seu nome na próxima mensagem. |
| `default`, mesmo ID e novo processo | Qual é meu nome? | Lúcia. |
| `classify-once` | Meu pedido ainda não chegou. | `{"intent":"pay","probability":0.045101069989442376}` |
| `force-order-lookup` *(com `stop_on_first_tool` na versão anterior)* | Verifique o pedido PED-001. | `{"reference":"PED-001","description":"Pedido de demonstração","id":1,"status":"created"}` |

A classificação de `pay` apresenta baixa confiança porque o modelo TF-IDF + Regressão Logística foi treinado no corpus Bitext em inglês.

### Integração com a API principal em 10/12/2026

A API `src.main` foi iniciada com SQLite temporário e carregou o modelo no
startup. Com uma conta de demonstração, `POST /classify` retornou `track_order`
para “Where is my order?” com probabilidade aproximada de 0,386. Uma solicitação
de reembolso de demonstração foi criada e `force-refund-lookup` retornou seu
status `pending`. Os dados eram fictícios; isso não demonstra desempenho em
português nem qualidade para produção.
