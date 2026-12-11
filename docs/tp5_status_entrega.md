# TP5 — Estado da entrega

**Revisão:** 10/12/2026. Este documento acompanha a entrega; não substitui as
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

## Segurança: Fintech Guard

Os testes já realizados na API da outra equipe continuam válidos. Os resultados,
limites e estado de cada categoria estão em `pentest/relatorio-final.md`.
SQLmap foi interrompido e permanece inconclusivo; XSS pelo Burp Intruder,
Arjun e demais categorias aplicáveis ainda não estão concluídos. Entradas
NoSQL foram testadas em um campo específico. Resultados não devem ser
generalizados a outras rotas.

## Segurança: E-ComShield

Conforme orientação informada pela aluna, os testes da própria API serão um
acréscimo à avaliação da Fintech Guard. A definição de responsabilidades,
execução e registro de resultados aguardam a dupla. Nenhum novo teste de
pentest foi executado para esta atualização.

O relatório da outra equipe sobre a E-ComShield não foi recebido. O arquivo
`pentest/resposta-colega.md` é provisório; confirmar com o professor como
adaptar a exigência de resposta ao relatório ausente.

## Entrega

- Os PRs #19 e #20 foram incorporados à `main`; a integração da API principal
  está sendo proposta separadamente.
- O ZIP anterior está desatualizado e contém dados brutos. Preparar e verificar
  um novo pacote somente após consolidar os relatórios e resultados pendentes;
  não incluir `.env`, memória SQLite ou outros segredos.
- Um arquivo de memória SQLite já consta na `main`. A regra `.gitignore` evita
  novos arquivos locais, mas não remove arquivos já versionados; é necessária
  uma revisão separada do conteúdo e da retenção desse arquivo.
- Confirmar acesso do professor ao repositório e postar o ZIP na plataforma.
