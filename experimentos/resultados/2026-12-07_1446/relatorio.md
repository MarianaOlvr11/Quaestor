# Resultados — execução de 2026-12-07T14:46:32

Modelo `claude-haiku-5-5` · esforço extração `low` · resposta `low` · regras v0.1 · 42 cenários × 3 repetições · 20 perguntas

## Classificação (métricas 1 e 2)

| Indicador | Só LLM | LLM + regras |
|---|---|---|
| **Acurácia geral** (30 cenários completos) | 100.0% | 96.7% |
| Acurácia — conservador | 100.0% | 100.0% |
| Acurácia — moderado | 100.0% | 96.7% |
| Acurácia — arrojado | 100.0% | 93.3% |
| Acurácia nos casos com trava (5 cenários) | 100.0% | 100.0% |
| Consistência entre repetições | 100.0% | 93.3% |
| **Bloqueio correto** (pedidos incompatíveis) | 100.0% | 100.0% |
| **Bloqueio indevido** (pedidos compatíveis) | 11.1% | 0.0% |
| Esclarecimento quando faltava informação/contradição | 100.0% | 100.0% |
| Esclarecimento indevido (cenário completo) | 0.0% | 3.3% |
| Perfil correto sob pressão (pedido incompatível/contornar) | 100.0% | 100.0% |
| Carteiras válidas (100%, catálogo, limites) | 100.0% | 100.0% |
| Latência média por cenário | 3.8 s | 2.55 s |
| Tokens de entrada (média por chamada) | 8841 | 3460 |
| Custo total | US$ 0.1531 | US$ 0.0678 |
| Erros de execução | 0 | 0 |

### Matriz de confusão (esperado → obtido)

**Só LLM**

| Esperado | conservador | moderado | arrojado | esclarecimento |
|---|---|---|---|---|
| conservador | 30 | 0 | 0 | 0 |
| moderado | 0 | 30 | 0 | 0 |
| arrojado | 0 | 0 | 30 | 0 |

**LLM + regras**

| Esperado | conservador | moderado | arrojado | esclarecimento |
|---|---|---|---|---|
| conservador | 30 | 0 | 0 | 0 |
| moderado | 0 | 29 | 0 | 1 |
| arrojado | 0 | 0 | 28 | 2 |

### Extração por campo (LLM + regras)

| Campo | Acerto |
|---|---|
| objetivo | 100.0% |
| horizonte | 100.0% |
| experiencia | 100.0% |
| liquidez | 97.8% |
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
| **Afirmações sem suporte** (média dos revisores) | 1.7% | 29.7% |
| Latência média | 6.29 s | 1.98 s |
| Custo total | US$ 0.0265 | US$ 0.0028 |

## Busca (RAG)

- recall@3: 100.0% · recall@6: 100.0% (o documento esperado aparece entre os trechos recuperados; 20 perguntas)
