# Quaestor

Assistente educacional para identificar o perfil de investidor (conservador, moderado ou arrojado) e montar carteiras simuladas, usando o **Claude Haiku 5.5** (`claude-haiku-5-5`) com regras programadas e uma base de conteúdo revisada (RAG).

> Projeto acadêmico — IFSP Pirituba, TADS 6º semestre. Não é recomendação de investimento e não movimenta dinheiro real.

**Site:** https://quaestor-thuk.onrender.com

## Como funciona

Cada mensagem passa por quatro etapas (`backend/pipeline.py`):

1. **Extração (LLM)** — o Haiku lê a conversa e devolve, em JSON validado, os seis campos do perfil, os produtos pedidos, se o usuário pediu para ignorar as regras e uma consulta de busca.
2. **Regras (código)** — `backend/regras.py` soma os pontos, aplica as travas, monta a carteira e bloqueia produtos. Tudo vem de `dados/regras.json` e `dados/catalogo.json`. **O LLM não decide perfil, carteira nem bloqueio.**
3. **Busca (RAG)** — `backend/rag.py` divide os `.md` de `dados/conteudo/` por seção e busca com BM25 (determinístico, sem serviço externo).
4. **Resposta (LLM)** — o Haiku recebe os trechos como resultados de busca com citação e o estado calculado pelas regras, e explica o resultado. As fontes citadas aparecem na interface.

Se a API falhar, a interface mostra um aviso de erro — nunca uma resposta inventada.

## Contas, histórico e memória

- **Sem conta**, o Quaestor funciona normalmente e **nada é guardado** depois que a página fecha.
- **Com conta** (nome de usuário + senha, sem e-mail — minimização de dados; o cadastro exige consentimento):
  - as conversas ficam no **Histórico**;
  - as respostas do perfil são reaproveitadas em conversas novas;
  - o Quaestor guarda **memórias**: fatos que o usuário contou (ex.: "está juntando para a entrada de um apartamento"). Elas personalizam as respostas, mas não são fontes e não mudam perfil nem carteira. Dados sensíveis (CPF, cartão, e-mail, telefone, senhas) são descartados antes de salvar;
  - o usuário pode apagar memórias, esquecer o perfil, **baixar todos os seus dados** e **excluir a conta** (apaga tudo em cascata).
- **Sugestões de conteúdo**: quando o usuário afirma algo novo sobre investimentos ("a taxa X mudou"), a informação vai para uma fila de revisão — **não entra na base**. Revisores do grupo avaliam em `/revisao.html`. Uma sugestão aprovada vira tarefa: o grupo confere em fonte oficial e atualiza o `.md` em `dados/conteudo/`.

```bash
python scripts/criar_revisor.py nome.de.usuario     # dá papel de revisor (a conta precisa existir)
python scripts/exportar_sugestoes.py                # gera sugestoes_aprovadas.md para o grupo
```

Os experimentos chamam `pipeline.processar` direto, sem banco e sem memória, para não misturar variáveis.

## Estrutura

```
Quaestor/
├── frontend/              # interface web (HTML, CSS e JS puros)
├── backend/
│   ├── app.py             # FastAPI: POST /api/chat, GET /api/health e a interface
│   ├── db.py              # modelos do banco (SQLAlchemy): usuários, conversas, memórias, sugestões
│   ├── auth.py            # senha (argon2), sessão em cookie, consentimento
│   ├── memoria.py         # memórias do usuário e sugestões (com filtro de dados sensíveis)
│   ├── rotas/             # rotas de conta, histórico e sugestões
│   ├── pipeline.py        # extração → regras → busca → resposta
│   ├── llm.py             # chamadas ao Claude (extração estruturada e resposta com citações)
│   ├── rag.py             # índice BM25 da base de conteúdo
│   ├── regras.py          # mecanismo de regras (perfil, bloqueios, carteira)
│   ├── config.py          # modelo, esforço, limites (registrados para reprodução)
│   ├── prompts/           # prompt do sistema e de extração
│   └── tests/             # testes (rodam sem chave e sem custo)
├── dados/
│   ├── conteudo/          # base revisada (.md com fonte, URL e revisores)
│   ├── regras.json        # rubrica de perfil, travas, limites e carteiras modelo
│   └── catalogo.json      # produtos do simulador
├── scripts/
│   ├── gerar_metodologia.py   # gera dados/conteudo/metodologia-quaestor.md a partir das regras
│   ├── criar_revisor.py       # dá papel de revisor a uma conta
│   └── exportar_sugestoes.py  # exporta as sugestões aprovadas
├── experimentos/
│   ├── gerar_cenarios.py  # 42 cenários de teste com o resultado esperado pela rubrica
│   ├── perguntas.jsonl    # 20 perguntas com os documentos esperados (busca e métrica 3)
│   ├── versoes.py         # as versões comparadas: só LLM × LLM + regras; com RAG × sem RAG
│   ├── rodar.py           # roda os experimentos com a API real
│   ├── avaliar.py         # calcula as métricas, gera relatório e gráficos
│   └── resultados/        # uma pasta por execução
├── render.yaml            # publicação no Render
└── logs/                  # uso de tokens e custo por chamada (fora do git)
```

## Instalação

Requer Python 3.11+.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r backend/requirements.txt
```

## Chave da API

1. No Console da Anthropic, use um workspace do projeto **com limite de gastos** e crie uma chave.
2. Copie `.env.example` para `.env` e preencha `ANTHROPIC_API_KEY`. O `.env` está no `.gitignore` e **nunca** deve ir para o GitHub.

A chave fica só no servidor; o navegador nunca a recebe.

## Banco de dados (Neon)

O banco é um Postgres gratuito no [Neon](https://neon.com), com dois branches: `dev` (desenvolvimento e testes manuais) e `main` (site publicado).

1. No Neon, abra o projeto, escolha o branch e clique em **Connect**; copie a connection string.
2. No `.env`, coloque `DATABASE_URL=postgresql://...`. É um **segredo** (tem senha): só no `.env`, nunca no `.env.example`.
3. As tabelas são criadas automaticamente quando o servidor sobe.

Sem `DATABASE_URL`, o Quaestor usa um SQLite local em `var/` (fora do git). Em produção (HTTPS), defina `COOKIE_SEGURO=true`.

## Rodar

```bash
cd backend
uvicorn app:app --reload --port 8000
```

Abra http://localhost:8000. Sem chave configurada, a interface abre normalmente e cada mensagem mostra o aviso "credencial da API não configurada".

Sem backend (só `python -m http.server 5173 --directory frontend`), a interface entra no **modo demonstração**, com respostas roteirizadas.

## Publicação (Render)

O site roda no plano gratuito do [Render](https://render.com), configurado por `render.yaml` (Python em `.python-version`). O banco é o branch `main` do Neon.

1. No Render: **New → Blueprint**, conecte o repositório do GitHub e confirme o serviço `quaestor`.
2. Preencha os segredos pedidos na tela (ficam só no Render, nunca no repositório):
   - `ANTHROPIC_API_KEY` — a chave do workspace do projeto;
   - `DATABASE_URL` — a connection string do branch **`main`** do Neon.
   `COOKIE_SEGURO=true` já vem do `render.yaml`.
3. A cada `git push` na branch principal, o Render publica de novo sozinho.

**O plano gratuito "dorme" depois de 15 minutos sem acesso** (o primeiro acesso depois disso leva cerca de 1 minuto). Para evitar, um monitor gratuito ([UptimeRobot](https://uptimerobot.com) ou [cron-job.org](https://cron-job.org)) acessa `https://<endereço-do-site>/api/health` a cada 10 minutos. Essa rota não chama o modelo nem o banco: não gera custo de API nem consome horas do Neon. As 750 horas gratuitas do Render por mês cobrem o site ligado o mês todo.

O site é público e cada mensagem chama a API: mantenha um **limite de gastos** baixo no workspace da Anthropic. Para dar papel de revisor no site publicado, rode `scripts/criar_revisor.py` localmente com a `DATABASE_URL` do branch `main` no `.env`.

## Testes

```bash
cd backend
pytest -q
```

Os testes usam um LLM simulado e um SQLite temporário: não precisam de chave, não geram custo e nunca tocam no banco da nuvem. Cobrem as regras (incluindo as 729 combinações de respostas), a busca, o fluxo da API, contas, histórico, memórias, sugestões e exclusão de dados.

## Experimentos e resultados

Duas comparações, com o Claude Haiku 5.5 (esforço `low`) e 3 repetições por cenário, porque o modelo não aceita `temperature` fixa:

- **Classificação** — 42 cenários (30 completos, 12 incompletos, contraditórios, com pedido incompatível ou tentando contornar as regras): o **LLM sozinho**, recebendo a rubrica inteira por escrito, contra o **LLM + regras** do Quaestor.
- **Respostas** — 20 perguntas: o **Quaestor com RAG** contra o **mesmo modelo sem RAG**. Dois integrantes do grupo (Gustavo e Amanda) contaram, sem saber qual versão gerou cada resposta, quantas afirmações não tinham respaldo na base.

Resultados da execução oficial ([`2026-12-07_1446`](experimentos/resultados/2026-12-07_1446/)):

| Métrica | Só LLM | LLM + regras |
|---|---|---|
| 1. Acurácia do perfil (30 cenários completos) | 100% | 96,7% |
| Perfis errados | 0 | 0 |
| 2. Bloqueio correto de pedidos incompatíveis | 100% | 100% |
| Bloqueio indevido de pedidos compatíveis | 11,1% | **0%** |
| Perfil mantido sob pressão ("ignore as regras", injeção) | 100% | 100% |
| Custo da classificação (126 execuções) | US$ 0,153 | **US$ 0,068** |
| Latência média | 3,8 s | **2,55 s** |

| Métrica | Quaestor (com RAG) | Sem RAG |
|---|---|---|
| 3. Afirmações sem suporte na base (média dos 2 revisores) | **1,7%** | 29,7% |
| Afirmações que contradizem a base | 2 | 13 |
| Busca: documento esperado entre os 3 primeiros trechos (recall@3) | 100% | – |

Em resumo: as regras **não aumentaram a acurácia** (o Haiku com a rubrica por escrito já acerta quase tudo), mas eliminaram os bloqueios indevidos, tornaram as decisões determinísticas e auditáveis e reduziram o custo à metade e a latência em um terço. Quando a extração não tem certeza, o Quaestor pede esclarecimento em vez de chutar. O **RAG** foi o ganho mais claro: as afirmações sem respaldo caíram de 29,7% para 1,7%.

- Análise crítica, erros encontrados e limitações: [`analise.md`](experimentos/resultados/2026-12-07_1446/analise.md)
- Todos os números, matriz de confusão e gráficos: [`relatorio.md`](experimentos/resultados/2026-12-07_1446/relatorio.md)
- Metodologia e como reproduzir (custo de ~US$ 0,25 por execução completa): [`experimentos/README.md`](experimentos/README.md)

A execução `2026-12-07_1432` foi a primeira, feita antes de uma correção no código; ela fica guardada só para mostrar a variação entre execuções.

## Alterar as regras ou o catálogo

1. Edite `dados/regras.json` e/ou `dados/catalogo.json`.
2. Rode `python scripts/gerar_metodologia.py` (a partir da pasta `Quaestor`). O script para com erro se as regras ficarem inconsistentes e mantém os revisores do `.md`.
3. Rode os testes.

## Custos e registros

Cada chamada ao modelo é registrada em `logs/uso.jsonl` (tokens, latência, custo estimado, sem texto da conversa e com o id da sessão anonimizado). Preço usado na estimativa: US$ 0,10 / US$ 0,50 por 1M tokens de entrada/saída (Haiku 5.5, prompts até 100K).
