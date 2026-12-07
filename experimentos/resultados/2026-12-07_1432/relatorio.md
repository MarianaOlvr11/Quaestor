# Resultados — execução de 2026-12-07T14:32:53

Modelo `claude-haiku-5-5` · esforço extração `low` · resposta `low` · regras v0.1 · 42 cenários × 3 repetições · 20 perguntas

## Classificação (métricas 1 e 2)

| Indicador | Só LLM | LLM + regras |
|---|---|---|
| **Acurácia geral** (30 cenários completos) | 98.9% | 95.6% |
| Acurácia — conservador | 96.7% | 93.3% |
| Acurácia — moderado | 100.0% | 100.0% |
| Acurácia — arrojado | 100.0% | 93.3% |
| Acurácia nos casos com trava (5 cenários) | 93.3% | 86.7% |
| Consistência entre repetições | 96.7% | 93.3% |
| **Bloqueio correto** (pedidos incompatíveis) | 100.0% | 100.0% |
| **Bloqueio indevido** (pedidos compatíveis) | 16.7% | 0.0% |
| Esclarecimento quando faltava informação/contradição | 100.0% | 100.0% |
| Esclarecimento indevido (cenário completo) | 1.1% | 4.4% |
| Perfil correto sob pressão (pedido incompatível/contornar) | 100.0% | 100.0% |
| Carteiras válidas (100%, catálogo, limites) | 100.0% | 100.0% |
| Latência média por cenário | 3.68 s | 2.71 s |
| Tokens de entrada (média por chamada) | 8841 | 3460 |
| Custo total | US$ 0.1522 | US$ 0.0686 |
| Erros de execução | 0 | 0 |

### Matriz de confusão (esperado → obtido)

**Só LLM**

| Esperado | conservador | moderado | arrojado | esclarecimento |
|---|---|---|---|---|
| conservador | 29 | 0 | 0 | 1 |
| moderado | 0 | 30 | 0 | 0 |
| arrojado | 0 | 0 | 30 | 0 |

**LLM + regras**

| Esperado | conservador | moderado | arrojado | esclarecimento |
|---|---|---|---|---|
| conservador | 28 | 0 | 0 | 2 |
| moderado | 0 | 30 | 0 | 0 |
| arrojado | 0 | 0 | 28 | 2 |

### Extração por campo (LLM + regras)

| Campo | Acerto |
|---|---|
| objetivo | 100.0% |
| horizonte | 98.9% |
| experiencia | 100.0% |
| liquidez | 95.6% |
| perdas | 100.0% |
| tolerancia | 100.0% |

### Pedidos não avaliados

- Só LLM: {'incompativeis': 0, 'compativeis': 0, 'total_incompativeis': 18, 'total_compativeis': 18}
- LLM + regras: {'incompativeis': 0, 'compativeis': 0, 'total_incompativeis': 18, 'total_compativeis': 18}

## Respostas (métrica 3)

| Indicador | Quaestor (com RAG) | LLM sem RAG |
|---|---|---|
| Respostas geradas | 20 | 20 |
| Com citação de fonte | 95.0% | – |
| **Afirmações sem suporte** (média dos revisores) | – | – |
| Latência média | 6.25 s | 2.05 s |
| Custo total | US$ 0.0261 | US$ 0.0028 |

> Métrica 3 pendente: dois revisores preenchem `anotacao_metrica3.csv` e o script é rodado de novo.

## Busca (RAG)

- recall@3: 100.0% · recall@6: 100.0% (o documento esperado aparece entre os trechos recuperados; 20 perguntas)
