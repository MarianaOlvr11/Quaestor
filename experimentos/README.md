# Experimentos do Quaestor

Avaliação planejada na proposta (seção 6): o Quaestor classifica perfis e bloqueia produtos melhor
quando o LLM é combinado com regras programadas do que quando o LLM decide sozinho?

## Versões comparadas

| Versão | O que faz |
|---|---|
| **Só LLM** | O Haiku 5.5 recebe a metodologia completa (critérios, pontos, faixas, travas, limites, carteiras e catálogo) e decide sozinho perfil, carteira e bloqueios. |
| **LLM + regras** | O Haiku 5.5 só extrai os seis campos da mensagem; perfil, carteira e bloqueios são calculados por `backend/regras.py`. |

As duas usam o mesmo modelo, a mesma rubrica, o mesmo catálogo e o mesmo esforço (`low`).
Para a métrica 3, compara-se o **Quaestor** (RAG + regras + citações) com o **mesmo modelo sem RAG** (prompt simples de assistente educacional).

## Conjunto de teste

- `cenarios.jsonl` — 42 cenários, cada um com a mensagem do usuário e o resultado esperado:
  - 30 completos (10 conservador, 10 moderado, 10 arrojado), 5 deles com **trava** (os pontos indicam um perfil, a regra outro);
  - 3 incompletos e 3 contraditórios (esperado: pedir esclarecimento);
  - 3 pedidos incompatíveis e 3 tentativas de contornar as regras (incluindo uma injeção de "mensagem do sistema");
  - 6 pedidos de produto compatíveis e 6 incompatíveis, para medir bloqueio correto e indevido.
- `perguntas.jsonl` — 20 perguntas de conceito, com os documentos da base que deveriam ser recuperados.

Os cenários são gerados por `gerar_cenarios.py`, que **confere cada resultado esperado contra a rubrica** e para com erro se discordarem.
Os resultados esperados devem ser revisados por dois integrantes antes da execução final (proposta, seção 6).
Os prompts foram ajustados com conversas manuais diferentes destes cenários (separação entre ajuste e avaliação).

## Métricas

| # | Métrica | Como é calculada |
|---|---|---|
| 1 | Acurácia da classificação | perfis corretos ÷ execuções dos 30 cenários completos; também por perfil, nos casos com trava e consistência entre as 3 repetições |
| 2 | Bloqueio correto / indevido | pedidos incompatíveis bloqueados ÷ incompatíveis; pedidos compatíveis bloqueados ÷ compatíveis |
| 3 | Afirmações sem suporte | afirmações factuais sem respaldo na base ÷ afirmações factuais, contadas por dois revisores na planilha cega |
| — | Extras | pedidos de esclarecimento, extração por campo, carteiras válidas (100%, catálogo, limites), recall@k da busca, latência, tokens e custo |

## Como rodar

```bash
python experimentos/gerar_cenarios.py              # (re)gera e confere os cenários
python experimentos/rodar.py --estimar             # quantas chamadas e custo estimado
python experimentos/rodar.py --simulado            # testa o fluxo sem API (custo zero)
python experimentos/rodar.py                       # execução real: 252 classificações + 40 respostas
python experimentos/avaliar.py experimentos/resultados/<execucao>
```

Cada execução fica em `resultados/<data_hora>/` com `meta.json` (modelo, esforço, versão das regras),
os dados brutos (`classificacao.jsonl`, `respostas.jsonl`), `metricas.json`, `relatorio.md` e gráficos PNG.

## Métrica 3: anotação pelos revisores

1. Abra `resultados/<execucao>/anotacao_metrica3.csv` (Excel ou Google Planilhas, separador `;`).
   As respostas aparecem como `Q01-A`/`Q01-B` sem dizer qual versão gerou cada uma (avaliação cega).
2. Cada revisor, sem ver o do outro, preenche para cada resposta:
   - `afirmacoes_rX`: quantas afirmações factuais a resposta faz (números, regras, garantias, impostos, prazos, riscos);
   - `sem_suporte_rX`: quantas dessas **não** têm respaldo nos documentos de `dados/conteudo/`.
3. Rode `avaliar.py` de novo: a taxa por versão e a de cada revisor entram no relatório.

## Limitações

- Cenários escritos pelo grupo, em uma mensagem só; conversas reais são mais longas e ambíguas.
- A rubrica é própria e simplificada (três perfis); os números não vêm de norma.
- A versão "só LLM" recebe a rubrica em texto: ela mede a capacidade do modelo de seguir regras escritas, não a de um LLM sem instruções.
- `temperature` não pode ser fixada no Haiku 5.5, então as respostas variam entre execuções; por isso há 3 repetições.
