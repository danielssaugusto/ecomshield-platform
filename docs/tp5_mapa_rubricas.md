# TP5 — Mapa das rubricas e evidências

Revisão de 11/12/2026. Este mapa facilita a conferência; não substitui os
registros originais, nem presume que o professor aceitará as exceções indicadas.

| Rubrica | Evidência disponível | Situação e limites |
| --- | --- | --- |
| SQLiteSession entre processos | [Demonstração real](agent_demo.md#reteste-de-memória-em-11122026) | O mesmo ID recuperou o nome em um segundo processo. |
| Ferramenta adicional com Pydantic | [Ferramentas e testes](agent_demo.md#ferramentas-function_tool-e-modelos-pydantic) | Consulta de reembolso tipada, chamada por `requests` à API local. |
| Classificar, responder e manter contexto | [Demonstração integrada](agent_demo.md#demonstração-integrada-em-processos-separados) | Dois processos com o mesmo ID preservaram o nome, classificaram o pedido e produziram resposta; exemplos em português são exploratórios. |
| `tool_use_behavior` e `tool_choice` | [Comparação real de modos](agent_demo.md#demonstração-integrada-em-processos-separados) | Resultados dos modos padrão, parada e ferramenta forçada; classificação inclui chamada adicional ao modelo multilíngue dentro da ferramenta. |
| SQLmap, comando e output | [Relatório, histórico Fintech Guard](../pentest/relatorio-final.md#registro-histórico--fintech-guard) e atualização da E-ComShield | Comando histórico com `--dbs`, `--level=2` e `--risk=2` foi interrompido; há apenas resumo da saída. Os comandos da E-ComShield não incluem `--dbs`. Falta anexar a saída original disponível. |
| NoSQL ou GraphQL com respostas | [Relatório, testes históricos](../pentest/relatorio-final.md#registro-histórico--fintech-guard) | Três operadores e respostas `422` no campo testado; não generalizar a outras rotas. |
| XSS com Burp Intruder e resposta | [Relatório da equipe](../pentest/relatorio-final.md#vulnerabilidades-encontradas) | PDF relata payloads, status e comprimentos; faltam respostas completas para verificar reflexão. |
| Cinco categorias OWASP API e SSRF/XXE com Collaborator | Mapa abaixo e [testes relatados pela equipe](../pentest/relatorio-final.md#vulnerabilidades-testadas-e-não-encontradas) | Há registros em várias categorias, com cobertura limitada. Interactsh foi usado como alternativa; faltam log individual e confirmação de aceitação pelo professor. |
| Endpoint, PoC, CVSS e vetor para cada vulnerabilidade | [Vulnerabilidades propostas](../pentest/relatorio-final.md#vulnerabilidades-encontradas) | O relatório da equipe apresenta três classificações com PoC e CVSS estimados; sua fundamentação e impacto precisam de revisão. O resultado `500` não comprova sozinho a causa, e a aceitação de texto com marcação não comprova execução de XSS. |
| Seções do relatório | [Relatório final](../pentest/relatorio-final.md) | Contém sumário, metodologia, observações, testes e conclusão; a cobertura de testes tem limites declarados. |
| Mitigações técnicas específicas | [Resposta técnica](../pentest/resposta-colega.md) | Propostas ligadas ao código para observações, condicionadas à confirmação de causa e impacto quando necessário. |
| Vulnerabilidades do colega e causas | [Origem e análise](../pentest/resposta-colega.md) | O relatório da outra equipe não foi recebido; a orientação informada foi usar o relatório da própria dupla. Confirmar aceitação com o professor. |
| Correções conectadas ao código | [Resposta técnica](../pentest/resposta-colega.md) | Código e correções analisados; a equivalência com o deploy testado não está comprovada. |
| Lições aprendidas e conceitos | [Lições aprendidas](../pentest/relatorio-final.md#lições-aprendidas) | Seção presente. |
| O que seria feito diferente | [Lições aprendidas](../pentest/relatorio-final.md#lições-aprendidas) | Apresenta medidas de planejamento, testes e rastreabilidade. |

## Correspondência com OWASP API Security Top 10:2023

A classificação das categorias segue a [OWASP API Security Top 10 2023](https://owasp.org/projects/api-security-project/).
O mapeamento descreve o **tema dos testes**, não confirma vulnerabilidades nem
significa que uma categoria inteira foi coberta.

| Categoria | Evidência limitada registrada |
| --- | --- |
| API1 — Broken Object Level Authorization | PDF relata bloqueio de acesso a review de terceiro em casos testados. |
| API2 — Broken Authentication | PDF relata teste pontual de JWT com algoritmo `none` rejeitado. |
| API3 — Broken Object Property Level Authorization | Testes automatizados locais de campos extras em cadastro, reviews e reembolsos; não são evidência do deploy ou da API adversária. |
| API5 — Broken Function Level Authorization | PDF relata bloqueio de alteração de reembolso por usuário viewer; outros papéis exigem cobertura adicional. |
| API7 — Server Side Request Forgery | PDF relata inspeção do esquema sem entrada URL identificada; aplicabilidade e cobertura são limitadas. |
| API8 — Security Misconfiguration | PDF relata documentação pública em um período; uma verificação posterior de `/openapi.json` recebeu `404`. |

## Próximos passos dependentes da equipe

1. Reunir a saída original do SQLmap, as respostas completas do Burp e o log
   ou captura do interactsh, com credenciais e dados pessoais removidos.
2. Revisar com a equipe as três classificações propostas na `main`, os CVSS e
   as diferenças entre os relatórios. Preservar resultados inconclusivos e não
   fabricar achados.
3. Confirmar com o professor a substituição do relatório adversário e do Burp
   Collaborator, além do tratamento da exigência de três achados.
4. Conciliar a branch de entrega com a `main`, atualizar o ZIP após novas
   evidências e postar na plataforma. A publicação no GitHub não é o envio.
