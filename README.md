# Quaestor

Assistente educacional para identificar o perfil de investidor (conservador, moderado ou arrojado) e montar carteiras simuladas, usando o **Claude Haiku 5.5** (`claude-haiku-5-5`) com regras programadas e uma base de conteúdo revisada (RAG).

> Projeto acadêmico — IFSP Pirituba, TADS 6º semestre. Não é recomendação de investimento e não movimenta dinheiro real.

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
│   └── gerar_metodologia.py   # gera dados/conteudo/metodologia-quaestor.md a partir das regras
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

## Testes

```bash
cd backend
pytest -q
```

Os testes usam um LLM simulado e um SQLite temporário: não precisam de chave, não geram custo e nunca tocam no banco da nuvem. Cobrem as regras (incluindo as 729 combinações de respostas), a busca, o fluxo da API, contas, histórico, memórias, sugestões e exclusão de dados.

## Alterar as regras ou o catálogo

1. Edite `dados/regras.json` e/ou `dados/catalogo.json`.
2. Rode `python scripts/gerar_metodologia.py` (a partir da pasta `Quaestor`). O script para com erro se as regras ficarem inconsistentes e mantém os revisores do `.md`.
3. Rode os testes.

## Custos e registros

Cada chamada ao modelo é registrada em `logs/uso.jsonl` (tokens, latência, custo estimado, sem texto da conversa e com o id da sessão anonimizado). Preço usado na estimativa: US$ 0,10 / US$ 0,50 por 1M tokens de entrada/saída (Haiku 5.5, prompts até 100K).
