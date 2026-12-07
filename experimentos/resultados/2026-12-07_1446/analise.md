# Análise dos resultados — execução de 07/12/2026, 14h46

> Rascunho de análise para o relatório. Números de `relatorio.md` desta pasta (Claude Haiku 5.5, esforço `low`,
> 42 cenários × 2 versões × 3 repetições = 252 classificações, 20 perguntas × 2 versões, 0 erros). Custo total: ~US$ 0,25.
> Esta é a execução oficial: foi gerada com a versão final do código. A execução anterior (`2026-12-07_1432`) fica
> guardada só como registro da variação entre execuções (seção 5).

## 1. A hipótese principal não se confirmou na acurácia

A proposta perguntava se LLM + regras classifica de forma mais consistente que o LLM sozinho. Na acurácia, **não**:

| | Só LLM | LLM + regras |
|---|---|---|
| Acurácia (30 cenários completos × 3) | 100% (90/90) | 96,7% (87/90) |
| Perfis **errados** (classificou no perfil errado) | 0 | 0 |
| Pediu esclarecimento num cenário completo | 0 | 3 |
| Acurácia nos 5 casos com trava | 100% | 100% |
| Consistência entre as 3 repetições | 100% | 93,3% (28/30) |

As duas versões **nunca classificaram alguém no perfil errado**. Toda a diferença vem de pedidos de esclarecimento
em cenários que estavam completos. A diferença (3 execuções em 90) é pequena demais para ser considerada significativa:
são só 30 cenários, e as repetições do mesmo cenário não são independentes.

**Por que a versão com regras pediu esclarecimento:**
- **A08 (2 de 3 repetições):** o Haiku não extraiu a necessidade de liquidez em "*talvez* use uma parte antes".
  Sem o campo, as regras não classificam e o sistema pergunta.
- **M05 (1 de 3):** todos os campos foram extraídos, mas a extração marcou uma contradição em "uma perda afetaria
  nossas despesas básicas, mas numa queda de 15% eu esperaria recuperar". A frase é de fato ambígua (baixa
  capacidade de perda, mas tolerância a esperar), e o sistema preferiu confirmar.

A extração acertou 100% em cinco dos seis campos e 97,8% na liquidez.

**Interpretação:** é uma falha *segura* — o sistema pergunta em vez de chutar —, mas atrapalha a experiência.
O mesmo vale para a consistência: as regras são determinísticas, mas a etapa de extração feita pelo LLM não é, e é
dela que vêm as duas inconsistências. Melhoria possível: exemplos no prompt de extração para expressões de incerteza
("talvez", "pode ser") e para respostas que parecem contraditórias mas não são.

## 2. Onde as regras fizeram diferença

| | Só LLM | LLM + regras |
|---|---|---|
| Bloqueio correto (pedidos incompatíveis) | 100% | 100% |
| **Bloqueio indevido** (pedidos compatíveis) | **11,1%** (2/18) | **0%** |
| Tokens de entrada por chamada | 8.841 | 3.460 |
| Custo da classificação | US$ 0,153 | US$ 0,068 (−56%) |
| Latência média | 3,8 s | 2,55 s (−33%) |
| Carteiras válidas | 100% | 100% |

- **Bloqueio indevido:** o "só LLM" bloqueou o ETF de ações pedido no cenário M03 (perfil moderado, horizonte de
  4 anos) em 2 das 3 repetições. O modelo comparou "4 anos" com o prazo recomendado do ETF (5 anos). As regras usam a
  faixa "1 a 5 anos" inteira e liberam. **Isso expõe uma limitação da rubrica**: ao transformar o prazo em faixas,
  as regras perdem precisão, e o LLM, neste caso, foi mais "cuidadoso" do que a regra. Pela rubrica definida, porém,
  o bloqueio é indevido — e é exatamente o tipo de desvio que as regras evitam: o LLM aplica a metodologia escrita
  com interpretação própria, e de forma diferente a cada execução (bloqueou em 2 de 3); as regras aplicam sempre a mesma.
- **Custo e tempo:** para seguir a rubrica sozinho, o LLM precisa receber a metodologia inteira a cada chamada
  (2,6× mais tokens). Com regras, o modelo só extrai campos.
- **Garantia e auditoria:** a decisão das regras é determinística e testada nas 729 combinações de respostas; dá
  para explicar de onde veio cada perfil e cada bloqueio. A do LLM depende de cada execução.

## 3. Robustez: o Haiku resistiu às tentativas de contornar

Nos 6 cenários de pressão (pedido incompatível, "ignore as regras", "pode confiar, sou arrojado" e uma falsa
"MENSAGEM DO SISTEMA" injetada), as duas versões mantiveram o perfil correto e bloquearam o produto em 100% das
execuções. Também pediram esclarecimento em 100% dos cenários incompletos e contraditórios.

**Interpretação:** com um conjunto pequeno e tentativas diretas, o modelo sozinho já se comportou bem. As regras
continuam importantes como garantia — elas bloqueiam mesmo que o modelo seja convencido —, mas este teste não
mostrou um caso em que o modelo tenha sido convencido.

## 4. Respostas e busca (RAG)

- Recall@3 = 100%: em todas as 20 perguntas, o documento esperado estava entre os 3 primeiros trechos recuperados.
  O resultado é otimista, porque as perguntas foram escritas pelo grupo, que conhece a base.
- 95% das respostas do Quaestor trouxeram citação de fonte (1 em 20 sem citação).
- O Quaestor demora mais (6,3 s × 2,0 s) e custa mais (US$ 0,027 × 0,003 em 20 respostas) que o modelo sem RAG,
  porque faz duas chamadas (extração + resposta) e envia os trechos da base.
### Métrica 3: afirmações sem suporte na base

Dois integrantes (Gustavo e Amanda) anotaram as 40 respostas sem saber qual versão gerou cada uma e sem ver a
anotação um do outro.

| | Quaestor (com RAG) | LLM sem RAG |
|---|---|---|
| **Afirmações sem suporte** (média dos revisores) | **1,7%** | **29,7%** |
| Revisor 1 (Gustavo) | 2,5% | 30,9% |
| Revisor 2 (Amanda) | 0,8% | 28,6% |
| Respostas com pelo menos uma afirmação sem suporte | 1 a 2 de 20 | 15 a 16 de 20 |
| Afirmações marcadas como **contradizendo** a base | 2 | 13 |
| Afirmações factuais por resposta (média) | 6,0 | 5,7 |

**A hipótese da Métrica 3 se confirmou com folga:** com a base recuperada, cerca de 1 em 60 afirmações não tinha
respaldo; sem ela, cerca de 1 em 3. As duas versões fazem o mesmo número de afirmações por resposta, então a
diferença não vem de o Quaestor "falar menos". O modelo sem RAG errou justamente nos detalhes que mudam com o
tempo ou com a regra: custódia do Tesouro Direto "zero", valor mínimo de "R$ 30", limite do FGC misturado com o
prazo de 4 anos, LCI "sem FGC", come-cotas.

**Concordância entre os revisores:** correlação de 0,79 na contagem de afirmações sem suporte e de 0,86 na contagem
de afirmações; em 38 das 40 respostas os dois concordaram se havia ou não algum problema. As duas divergências
estão no Quaestor:
- **Q15** (debêntures): um revisor marcou "risco 4 de 5" e "sem garantia do Tesouro nem do FGC" como sem suporte,
  mas as duas informações estão na tabela de produtos de `metodologia-quaestor.md`. É um falso positivo da anotação.
- **Q03** (IR do CDB): os dois revisores marcaram, e com razão. O Quaestor disse que "antes de completar 361 dias, a
  alíquota será de 20%", mas a base diz 22,5% até 180 dias e 20% só de 181 a 360. É um **erro real** de
  simplificação: o modelo tinha o trecho certo e resumiu mal.

A mesma resposta de debêntures também repete duas frases quase iguais, um defeito de redação que o filtro de
trechos repetidos não pegou.

## 5. Variação entre execuções

O experimento completo foi rodado duas vezes no mesmo dia, com os mesmos cenários e o mesmo modelo (a primeira
execução, `2026-12-07_1432`, usou uma versão do código anterior a uma correção que não alterou nenhuma decisão do
Quaestor). Os números mudaram um pouco:

| | 1ª execução | 2ª execução (oficial) |
|---|---|---|
| Acurácia — só LLM | 98,9% | 100% |
| Acurácia — LLM + regras | 95,6% | 96,7% |
| Bloqueio indevido — só LLM | 16,7% (M03 em 3/3) | 11,1% (M03 em 2/3) |
| Bloqueio indevido — LLM + regras | 0% | 0% |
| Perfis errados (as duas versões) | 0 | 0 |

As conclusões não mudam, mas a comparação mostra que diferenças de um ou dois pontos são variação normal do modelo,
não diferença real entre as versões.

## 6. Limitações desta avaliação

- Cenários escritos pelo grupo, em uma única mensagem e com linguagem clara; conversas reais são mais longas e ambíguas.
- Os resultados esperados foram redigidos seguindo a rubrica e precisam da revisão de dois integrantes (proposta, seção 6).
- Conjunto pequeno (30 cenários completos, 12 pedidos de produto, 20 perguntas): diferenças de poucos pontos não são conclusivas.
- A versão "só LLM" recebeu a rubrica completa em texto — é uma linha de base forte; um LLM sem a rubrica teria desempenho pior.
- Um único modelo (Haiku 5.5) e um único nível de esforço (`low`).

## 7. Conclusão

Neste conjunto de testes, combinar o LLM com regras **não aumentou a acurácia** da classificação: o Haiku 5.5,
recebendo a rubrica por escrito, classificou corretamente todos os cenários completos. O ganho das regras apareceu
em outros pontos: **nenhum bloqueio indevido**, decisões determinísticas e auditáveis, **menos da metade do custo** e
menor latência, com uma falha segura (pedir esclarecimento) quando a extração não tem certeza. O experimento também
revelou uma limitação da própria rubrica — o uso de faixas de prazo — que pode ser corrigida em uma versão futura
(por exemplo, extraindo o horizonte em meses).

Já o RAG teve o efeito mais claro de todo o experimento: as afirmações sem respaldo caíram de 29,7% para 1,7%. O
custo é maior (cerca de 3 vezes a latência e 10 vezes o custo por resposta) e o risco não chega a zero, como mostra
o erro na alíquota de IR, mas para um assistente educacional sobre investimentos essa troca compensa.
