# TP5 — Estado da entrega

**Revisão:** 11/12/2026. Este documento acompanha a entrega; não substitui as
evidências originais nem afirma que as pendências foram concluídas.

## Agente e API

| Rubrica | Estado | Evidência |
| --- | --- | --- |
| Memória persistente entre processos | Demonstrado | `docs/agent_demo.md`: conversa com mesmo ID após novo processo. |
| Ferramenta adicional tipada | Implementada | `lookup_refund_status` usa modelo Pydantic e `requests` para consultar a API principal. |
| Controle de ferramentas | Demonstrado | `stop_on_first_tool` e `tool_choice`; comparação registrada em `docs/agent_demo.md`. |
| Classificador integrado | Implementado e testado localmente | `POST /classify` na API `src.main`, protegido por JWT e carregado no startup. |
| Modelo em português | Limitação conhecida | O modelo foi treinado em inglês; uma mensagem em português gerou resultado de baixa confiança. Não usar como evidência de desempenho em produção. |
| Docker | Não verificado | A imagem foi atualizada para incluir o modelo, mas sua construção ainda depende de um Docker em execução. |

## Segurança: Fintech Guard — histórico

Os testes já realizados na API da outra equipe continuam válidos. Os resultados,
limites e estado de cada categoria estão em `pentest/avaliacao_parcial_fintech_guard.md`
e no registro histórico de `pentest/relatorio-final.md`.
SQLmap foi interrompido e permanece inconclusivo; XSS pelo Burp Intruder,
Arjun e demais categorias aplicáveis ainda não estão concluídos. Entradas
NoSQL foram testadas em um campo específico. Resultados não devem ser
generalizados a outras rotas.

## Segurança: E-ComShield

Conforme orientação do professor informada pela aluna, o relatório da própria
API é a referência principal desta entrega. Foi recebido em 11/12/2026 o PDF **Log Completo
de Pentest — EcomShield Platform**, que identifica a própria dupla como testers
e descreve recon, JWT, autorização e fuzzing. Seus resultados e limitações estão
resumidos em `pentest/resposta-colega.md` e `pentest/relatorio-final.md`.
As evidências individuais citadas no PDF e o commit implantado não foram
fornecidos. Não foram executados novos testes para esta revisão.

O relatório da outra equipe sobre a E-ComShield não foi recebido; a orientação
informada pela aluna é adaptar a entrega ao relatório da própria dupla, sem
atribuí-lo a terceiros. O PDF recebido inclui credenciais de teste, por isso não deve ser publicado
sem ocultação dos segredos.

### Conferência das rubricas de segurança

| Rubrica | Fintech Guard | E-ComShield no PDF recebido |
| --- | --- | --- |
| SQLmap `--dbs --level=2 --risk=2` | Interrompido; inconclusivo, comando redigido no relatório | Não consta no PDF |
| NoSQL e GraphQL | Operadores NoSQL em um campo; GraphQL não estabelecido | Não constam no PDF |
| XSS com Burp Intruder | Sondagens com `requests`, sem teste XSS no Intruder | Intruder foi usado para IDOR, não há teste XSS relatado |
| Mass assignment com Arjun | Não executado | Não consta no PDF; Wfuzz de parâmetros não equivale a Arjun/mass assignment |
| Lógica de negócio e race | Não executado na superfície observada | Não constam testes de concorrência no PDF |
| WAF/rate limit | Houve `403` em SQLmap; causa e cobertura inconclusivas | Há testes de autenticação, mas não há análise de evasão documentada |
| SSRF/XXE e Collaborator | Sem superfície identificada; sem log OOB | Não constam avaliação de superfície nem log OOB no PDF |
| Autorização BOLA/BFLA | Bloqueada por falta de segunda conta no escopo inicial | O PDF relata testes com duas contas, incluindo Intruder para reviews e `403` para PATCH de reembolso; cobertura limitada aos casos descritos |
| Três vulnerabilidades com PoC e CVSS | Nenhuma confirmada | PDF identifica documentação pública como exposição e controles rejeitados; não apresenta três vulnerabilidades confirmadas com CVSS e PoC |

As categorias condicionais só podem ser marcadas como não aplicáveis após
justificativa baseada na superfície efetivamente avaliada. O PDF relata
resultados, não entrega os arquivos de evidência que cita.

## Entrega

- Os PRs #19, #20 e #21 foram incorporados à `main`. A presente adaptação dos
  relatórios está local e precisa ser publicada.
- O ZIP anterior está desatualizado e contém dados brutos. Preparar e verificar
  um novo pacote somente após consolidar os relatórios e resultados pendentes;
  não incluir `.env`, memória SQLite ou outros segredos.
- Um arquivo de memória SQLite já consta na `main`. A regra `.gitignore` evita
  novos arquivos locais, mas não remove arquivos já versionados; é necessária
  uma revisão separada do conteúdo e da retenção desse arquivo.
- Confirmar acesso do professor ao repositório e postar o ZIP na plataforma.
