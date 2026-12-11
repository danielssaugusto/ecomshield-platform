# Demonstração do agente de atendimento - TP5

O código do agente está em `agents/customer_service_agent.py`. Ele usa
`Agent`, `@function_tool`, `Runner.run` e `SQLiteSession` do OpenAI Agents SDK.
O histórico fica em `data/agent_memory.sqlite3`; reutilizar o mesmo
`--conversation-id` mantém a conversa depois de fechar o processo.

As ferramentas da API principal têm entradas Pydantic tipadas.
`classify_customer_intent` recebe `IntentClassificationInput` e chama
`POST /classify`; `lookup_refund_status` recebe `RefundLookupInput` e chama
`GET /refunds/{refund_id}` via `requests`. A API verifica se a solicitação
pertence ao usuário autenticado ou se ele é administrador.

## Como executar

Em um terminal, inicie a API:

```bash
uvicorn src.main:app --reload
```

Configure primeiro o PostgreSQL e a `SECRET_KEY` conforme o README principal.
Registre uma conta de teste, obtenha um token em `/auth/token` e exporte:

```bash
export OPENAI_API_KEY='...'
export ECOMSHIELD_API_TOKEN='token-jwt-de-teste'
python agents/customer_service_agent.py --conversation-id tp5-demo \
  'Meu pedido ainda não chegou.'
```

Execute novamente o mesmo comando e ID para demonstrar a persistência entre
execuções. O banco pode ser verificado com:

```bash
sqlite3 data/agent_memory.sqlite3 '.tables'
```

## Controle de ferramentas

- `--mode default`: o modelo decide quando usar cada ferramenta.
- `--mode classify-once`: `tool_choice="classify_customer_intent"` força a
  classificação e `tool_use_behavior="stop_on_first_tool"` encerra após o
  resultado da ferramenta, sem uma rodada adicional do modelo.
- `--mode force-refund-lookup`: `tool_choice="lookup_refund_status"` força a
  consulta de reembolso. Use somente quando a mensagem fornecer o ID numérico:

```bash
python agents/customer_service_agent.py --mode force-refund-lookup \
  --conversation-id tp5-refund 'Verifique o reembolso 1.'
```

O modo `force-order-lookup` permanece disponível para a API acadêmica anterior
`ecomshield.main`, que possui `/orders/{reference}`; ele não deve ser usado com
`src.main`, que expõe reembolsos em vez de pedidos.

## Conversa sugerida para a demonstração

1. Cliente: "Meu pedido ainda não chegou. Como acompanho a entrega?"
2. Cliente: "Também quero saber se posso pedir reembolso."
3. Cliente: "Obrigado. Preciso falar com uma pessoa agora."

O script imprime a saída e registra a chamada no trace do Agents SDK. A
execução requer `OPENAI_API_KEY` e um JWT local válido; nenhuma transcrição foi
inventada ou incluída sem executar o agente.

## Verificação local em 04/12/2026

Foi gravada uma mensagem com `SQLiteSession.add_items` em um processo Python e
lida com `get_items` em outro processo usando o mesmo ID e arquivo SQLite. A
mensagem foi recuperada. Essa verificação confirma o armazenamento entre
processos, mas não demonstra uma resposta do modelo usando esse histórico.

A API foi iniciada com o modelo carregado e testada com duas contas locais:
registro, emissão de JWT, classificação autenticada e leitura do próprio pedido
responderam como esperado; a segunda conta recebeu 404 ao consultar o pedido,
e campos extras `status` e `user_id` não alteraram o pedido criado. A chamada
sem JWT ao classificador recebeu 401.

## Integração com a API principal em 10/12/2026

A API `src.main` foi iniciada com SQLite temporário e carregou o modelo no
startup. Com uma conta de demonstração, `POST /classify` retornou `track_order`
para “Where is my order?” com probabilidade aproximada de 0,386. Uma solicitação
de reembolso de demonstração foi criada e o modo `force-refund-lookup` retornou
seu status `pending` pela API principal. O exemplo usa dados fictícios e não
constitui avaliação de desempenho ou demonstração de qualidade em português.

## Demonstração real em 04/12/2026

Com a API acadêmica anterior `ecomshield.main` e uma conta de teste, cada comando iniciou um novo processo do
agente, usando um banco SQLite local. Saídas observadas:

| Modo e conversa | Entrada | Saída observada |
| --- | --- | --- |
| `default`, `tp5-memoria-v2` | Meu nome é Lúcia. Guarde meu nome para a próxima mensagem. | Prazer, Lúcia! Vou considerar seu nome na próxima mensagem. |
| `default`, mesmo ID e novo processo | Qual é meu nome? | Lúcia. |
| `classify-once` | Meu pedido ainda não chegou. | `{"intent":"pay","probability":0.045101069989442376}` |
| `force-order-lookup` | Verifique o pedido PED-001. | `{"reference":"PED-001","description":"Pedido de demonstração","id":1,"status":"created"}` |

Os modos de ferramenta encerraram com a resposta bruta da ferramenta. A
classificação de `pay` apresenta baixa confiança e não deve ser tratada como
intenção confiável; o modelo foi treinado em dados em inglês.

### Comparação de comportamento

Na execução adicional, com a mesma mensagem “Meu pedido ainda não chegou.”,
um agente com classificação forçada e comportamento padrão produziu uma chamada
de ferramenta, seu resultado e uma mensagem em português. Com
`stop_on_first_tool`, a execução terminou com o JSON de classificação, sem
mensagem posterior. Para “Olá, obrigado!”, a escolha automática respondeu
“Olá! Como posso ajudar?” sem ferramenta; ao forçar `classify_customer_intent`,
o agente executou a ferramenta e retornou o JSON. Os agentes e sessões eram
independentes. São exemplos observados, não garantia de escolha em toda execução.
