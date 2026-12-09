# TP4 - Classificador de intenções

- Pipeline: TF-IDF (1-2 gramas) + LogisticRegression
- Dados: 40.395 treino/validação e 4.489 teste
- GridSearchCV: 3 folds, métrica macro F1
- Parâmetros pesquisados: `tfidf__min_df` = [1, 2, 3]; `classifier__C` = [0.5, 1.0, 2.0]
- Melhores parâmetros: `{'classifier__C': 2.0, 'tfidf__min_df': 1}`
- Melhor macro F1 de validação cruzada: 0,9876

## Teste isolado

| Modelo | Accuracy | Macro F1 | ROC-AUC OvR macro |
| --- | ---: | ---: | ---: |
| Baseline (classe mais frequente) | 0,0223 | 0,0009 | N/A |
| Modelo ajustado | 0,9902 | 0,9903 | 1,0000 |

O ganho de macro F1 sobre a baseline foi 0,9893. A matriz de confusão está em
`matriz_confusao.png`; as métricas por classe estão em
`data/processed/tp4_intent_evaluation.json`.

## Limitação

O corpus Bitext é em inglês e híbrido/sintético; essas métricas in-distribution
não representam desempenho em produção nem em PT-BR. A avaliação humana externa
em português está documentada em `reports/ptbr_intent_validation/`.
