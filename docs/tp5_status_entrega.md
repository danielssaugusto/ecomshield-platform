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
| Modelo em português | Integração experimental | O agente usa `gpt-4.1-mini` e consulta a API local como referência. Em 100 frases fictícias, 98 coincidiram com os rótulos; após ajuste motivado pelos erros, as mesmas 100 coincidiram no reteste. Não houve anotação independente. A chamada adiciona custo e envia texto à OpenAI; o resultado não estabelece precisão em produção. O endpoint direto continua com o modelo em inglês. |
| Docker | Não verificado | A imagem foi atualizada para incluir o modelo, mas sua construção ainda depende de um Docker em execução. |
| Frontend sem documentação pública | Verificado localmente | Formulários de reserva e verificação independente de `/health`; teste em `tests/test_frontend_fallback.py`. Em 11/12/2026, no navegador e com SQLite temporário e `EXPOSE_DOCS=false`, cadastro e login retornaram `201`/`200`, criação de avaliação e reembolso retornou `201`, e ambos apareceram na listagem. O esquema retornou `404`. Não valida o deploy, o fluxo de administrador ou todos os formulários. |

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
atribuí-lo a terceiros. O PDF inclui credenciais de teste e já está na `main`;
é necessário substituir as credenciais e revisar o acesso ao arquivo.

### Conferência anterior das rubricas de segurança

A tabela abaixo se refere ao PDF anterior e à avaliação histórica da Fintech
Guard. Consulte a atualização do PDF de 15 páginas na seção Entrega.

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

O [mapa das rubricas](tp5_mapa_rubricas.md) reúne os caminhos das evidências,
os limites e os itens que ainda dependem da equipe e do professor.

**Atualização do PDF de 15 páginas:** o novo relatório descreve SQLmap,
Arjun, teste NoSQL, XSS com Burp Intruder, XXE bloqueado e concorrência; a
análise e as limitações estão na seção de atualização em
`pentest/relatorio-final.md`. Ainda faltam os arquivos de evidência individuais,
os corpos HTTP do XSS, o log OOB quando aplicável, demonstração de mass
assignment e três vulnerabilidades confirmadas com PoC e CVSS. Os comandos
SQLmap apresentados não incluem `--dbs`. A execução de concorrência relatada
usou `curl`/`xargs`, não Burp Intruder. O resultado não comprova sua causa raiz.

**Atualização adicional:** a `main` do GitHub recebeu um PDF de 16 páginas
que relata quatro tentativas XXE bloqueadas e nenhuma interação no interactsh.
Os logs e a captura do painel não foram fornecidos separadamente; a aceitação
do interactsh como substituto do Burp Collaborator depende do professor.
O relatório integrado da equipe atribui CVSS a três observações; essas
atribuições requerem revisão: erros `500` não demonstram sozinhos a causa, e a
aceitação de texto com marcação não demonstra execução de XSS. SQLmap com
`--dbs` e teste manual de mass assignment permanecem assinalados como pendentes
no relatório da equipe; os testes automatizados locais não comprovam o deploy.

Para localizar rapidamente as evidências do avaliador: memória, ferramentas e
comparação de modos estão em `docs/agent_demo.md`; operadores NoSQL e suas
respostas no histórico da Fintech Guard, lições aprendidas e uso de IA estão em
`pentest/relatorio-final.md`; causas e propostas técnicas estão em
`pentest/resposta-colega.md`. Os testes automatizados do agente e integração
passaram em 11/12/2026, conforme registrado na demonstração. As pendências de
pentest acima aguardam as evidências do colega e não devem ser presumidas como
concluídas.

- Os PRs #19, #20 e #21 foram incorporados à `main`. A adaptação dos relatórios
  foi publicada na branch `tp5-classificacao-entrega`; revisões posteriores
  precisam ser publicadas para aparecer no GitHub.
- O ZIP preparado reúne a documentação e os resultados disponíveis nesta branch.
  Atualizações e evidências adicionais do colega devem ser incorporadas quando
  recebidas. Não incluir `.env`, memória SQLite, PDF original com credenciais
  ou outros segredos.
- Um arquivo de memória SQLite já consta na `main`. A regra `.gitignore` evita
  novos arquivos locais, mas não remove arquivos já versionados; é necessária
  uma revisão separada do conteúdo e da retenção desse arquivo.
- Confirmar acesso do professor ao repositório e postar o ZIP na plataforma.
