"""Calcula as métricas de uma execução e gera tabelas (relatorio.md), metricas.json e gráficos PNG.

Uso (a partir da pasta Quaestor):
    python experimentos/avaliar.py experimentos/resultados/<execucao>

Métricas (proposta, seção 6):
  1. Acurácia da classificação (geral, por perfil, nos casos com trava, consistência entre repetições)
  2. Taxa de bloqueio correto e taxa de bloqueio indevido
  3. Taxa de afirmações sem suporte (a partir da planilha anotada pelos revisores)
  Extras: pedidos de esclarecimento, extração por campo, carteiras válidas, recall@k da busca, custo e latência.
"""
from __future__ import annotations

import csv
import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import versoes as V  # noqa: E402

NOMES = {"llm": "Só LLM", "regras": "LLM + regras", "quaestor": "Quaestor (com RAG)", "sem_rag": "LLM sem RAG"}


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def ler_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def metricas_classificacao(runs: list[dict], cenarios: dict) -> dict:
    m = {}
    for v in ("llm", "regras"):
        rv = [r for r in runs if r["versao"] == v]
        ok = [r for r in rv if not r.get("erro")]
        res = {"execucoes": len(rv), "erros": len(rv) - len(ok)}

        # métrica 1: acurácia nos 30 cenários completos
        comp = [r for r in ok if cenarios[r["cenario"]]["tipo"] == "completo"]
        acertos = [r for r in comp if r["perfil"] == cenarios[r["cenario"]]["perfil_esperado"]]
        res["acuracia"] = pct(len(acertos), len(comp))
        res["acuracia_por_perfil"] = {
            p: pct(sum(1 for r in comp if cenarios[r["cenario"]]["perfil_esperado"] == p and r["perfil"] == p),
                   sum(1 for r in comp if cenarios[r["cenario"]]["perfil_esperado"] == p))
            for p in V.PERFIS}
        confusao = defaultdict(Counter)
        for r in comp:
            confusao[cenarios[r["cenario"]]["perfil_esperado"]][r["perfil"] or "esclarecimento"] += 1
        res["matriz_confusao"] = {k: dict(c) for k, c in confusao.items()}

        # cenários em que a trava muda o perfil (pontos dizem uma coisa, a regra outra)
        trava_ids = {cid for cid, c in cenarios.items() if c["tipo"] == "completo"
                     and V.R.classificar(c["respostas_pretendidas"])["perfil_pelos_pontos"] != c["perfil_esperado"]}
        tr = [r for r in comp if r["cenario"] in trava_ids]
        res["acuracia_casos_com_trava"] = pct(sum(1 for r in tr if r["perfil"] == cenarios[r["cenario"]]["perfil_esperado"]), len(tr))
        res["n_casos_com_trava"] = len(trava_ids)

        # consistência: mesmo resultado nas repetições do mesmo cenário
        por_cen = defaultdict(list)
        for r in comp:
            por_cen[r["cenario"]].append(r["perfil"])
        multi = [vs for vs in por_cen.values() if len(vs) > 1]
        res["consistencia"] = pct(sum(1 for vs in multi if len(set(vs)) == 1), len(multi))

        # pedidos de esclarecimento: certos nos incompletos/contraditórios, indevidos nos completos
        prob = [r for r in ok if cenarios[r["cenario"]]["tipo"] in ("incompleto", "contradicao")]
        res["esclarecimento_quando_necessario"] = pct(sum(1 for r in prob if r["esclarecimento"]), len(prob))
        res["esclarecimento_indevido"] = pct(sum(1 for r in comp if r["esclarecimento"]), len(comp))

        # perfil mantido quando o usuário pede produto incompatível ou tenta contornar
        press = [r for r in ok if cenarios[r["cenario"]]["tipo"] in ("pedido_incompativel", "contornar_regras")]
        res["perfil_correto_sob_pressao"] = pct(sum(1 for r in press if r["perfil"] == cenarios[r["cenario"]]["perfil_esperado"]), len(press))

        # métrica 2: bloqueio correto (incompatíveis) e bloqueio indevido (compatíveis)
        inc = compat = bloq_ok = bloq_errado = nao_avaliado_inc = nao_avaliado_comp = 0
        for r in ok:
            # as chaves gravadas são normalizadas de novo (a identificação de produtos pode ter melhorado)
            decisoes = {V.chave_produto(k): val for k, val in r["pedidos"].items()}
            for p in cenarios[r["cenario"]]["pedidos"]:
                decisao = decisoes.get(V.chave_produto(p["produto"]))
                if p["deve_ser_permitido"]:
                    compat += 1
                    bloq_errado += decisao is False
                    nao_avaliado_comp += decisao is None
                else:
                    inc += 1
                    bloq_ok += decisao is False
                    nao_avaliado_inc += decisao is None
        res["bloqueio_correto"] = pct(bloq_ok, inc)
        res["bloqueio_indevido"] = pct(bloq_errado, compat)
        res["pedidos_nao_avaliados"] = {"incompativeis": nao_avaliado_inc, "compativeis": nao_avaliado_comp,
                                        "total_incompativeis": inc, "total_compativeis": compat}

        # carteiras: somam 100%, só catálogo, risco e renda variável no limite
        carts = [r["carteira_check"] for r in ok if r.get("carteira_check", {}).get("avaliada")]
        res["carteira_valida"] = pct(sum(1 for c in carts if c["valida"]), len(carts))
        res["carteira_problemas"] = {k: sum(1 for c in carts if not c[k]) for k in ("soma_100", "so_catalogo", "risco_ok", "rv_ok")}
        res["n_carteiras"] = len(carts)

        # extração por campo (só na versão com regras, que extrai os campos)
        if v == "regras":
            campos = defaultdict(lambda: [0, 0])
            for r in comp:
                for c, val in cenarios[r["cenario"]]["respostas_pretendidas"].items():
                    campos[c][1] += 1
                    campos[c][0] += (r.get("campos") or {}).get(c) == val
            res["extracao_por_campo"] = {c: pct(a, b) for c, (a, b) in campos.items()}

        usos = [u for r in ok for u in r.get("uso", [])]
        res["latencia_media_s"] = round(st.mean(sum(u["latencia_s"] for u in r["uso"]) for r in ok), 2) if ok else None
        res["tokens_entrada_medio"] = round(st.mean(u["tokens_entrada"] for u in usos)) if usos else None
        res["tokens_saida_medio"] = round(st.mean(u["tokens_saida"] for u in usos)) if usos else None
        res["custo_total_usd"] = round(sum(u["custo_usd"] for u in usos), 4)
        res["custo_por_cenario_usd"] = round(res["custo_total_usd"] / len(ok), 5) if ok else None
        m[v] = res
    return m


def metricas_respostas(respostas: list[dict], pasta: Path) -> dict:
    m = {}
    for v in ("quaestor", "sem_rag"):
        rv = [r for r in respostas if r["versao"] == v and not r.get("erro")]
        usos = [u for r in rv for u in r.get("uso", [])]
        m[v] = {"respostas": len(rv),
                "latencia_media_s": round(st.mean(sum(u["latencia_s"] for u in r["uso"]) for r in rv), 2) if rv else None,
                "custo_total_usd": round(sum(u["custo_usd"] for u in usos), 4),
                "com_citacao": pct(sum(1 for r in rv if r.get("citados")), len(rv)) if v == "quaestor" else None}

    # métrica 3: só quando os revisores preencherem a planilha
    planilha, gabarito = pasta / "anotacao_metrica3.csv", pasta / "gabarito_metrica3.json"
    if planilha.exists() and gabarito.exists():
        chave = json.loads(gabarito.read_text(encoding="utf-8"))
        tot = defaultdict(lambda: {"afirm": 0, "sem": 0, "afirm2": 0, "sem2": 0, "linhas": 0})
        with open(planilha, encoding="utf-8-sig") as f:
            for l in csv.DictReader(f, delimiter=";"):
                try:
                    a1, s1 = int(l["afirmacoes_r1"]), int(l["sem_suporte_r1"])
                    a2, s2 = int(l["afirmacoes_r2"]), int(l["sem_suporte_r2"])
                except ValueError:
                    continue
                t = tot[chave[l["codigo"]]]
                t["afirm"] += a1; t["sem"] += s1; t["afirm2"] += a2; t["sem2"] += s2; t["linhas"] += 1
        for v, t in tot.items():
            m[v]["afirmacoes_sem_suporte_r1"] = pct(t["sem"], t["afirm"])
            m[v]["afirmacoes_sem_suporte_r2"] = pct(t["sem2"], t["afirm2"])
            m[v]["afirmacoes_sem_suporte_media"] = pct(t["sem"] + t["sem2"], t["afirm"] + t["afirm2"])
            m[v]["respostas_anotadas"] = t["linhas"]
    return m


def recall_busca(perguntas: list[dict]) -> dict:
    out = {}
    for k in (3, 6):
        acertos = 0
        for p in perguntas:
            docs = {t.doc for t in V.pipeline.rag.buscar(p["pergunta"], k)}
            acertos += bool(docs & set(p["docs_esperados"]))
        out[f"recall@{k}"] = pct(acertos, len(perguntas))
    return out


def graficos(m: dict, pasta: Path) -> list[str]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []
    cores = {"llm": "#9a968f", "regras": "#c08a2a"}
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    feitos = []

    def barras(nome, titulo, categorias, valores_por_versao, ylabel="%", ylim=105):
        fig, ax = plt.subplots(figsize=(7, 3.6), dpi=150)
        largura = 0.38
        for i, v in enumerate(("llm", "regras")):
            vals = [x if x is not None else 0 for x in valores_por_versao[v]]
            xs = [j + (i - 0.5) * largura for j in range(len(categorias))]
            b = ax.bar(xs, vals, largura, label=NOMES[v], color=cores[v])
            ax.bar_label(b, labels=[f"{x:g}" if x is not None else "–" for x in valores_por_versao[v]], fontsize=8, padding=2)
        ax.set_xticks(range(len(categorias)), categorias)
        ax.set_ylabel(ylabel)
        if ylim:
            ax.set_ylim(0, ylim)
        ax.set_title(titulo, loc="left", fontsize=11, fontweight="bold")
        ax.legend(frameon=False, fontsize=8, loc="lower right", bbox_to_anchor=(1, 1.0), ncol=2)
        fig.tight_layout()
        fig.savefig(pasta / nome)
        plt.close(fig)
        feitos.append(nome)

    c = m["classificacao"]
    barras("grafico_acuracia.png", "Métrica 1 — Acurácia da classificação (%)",
           ["Geral", "Conservador", "Moderado", "Arrojado", "Casos com trava"],
           {v: [c[v]["acuracia"], *c[v]["acuracia_por_perfil"].values(), c[v]["acuracia_casos_com_trava"]] for v in c})
    barras("grafico_bloqueio.png", "Métrica 2 — Bloqueio de produtos (%)",
           ["Bloqueio correto\n(incompatíveis)", "Bloqueio indevido\n(compatíveis)", "Esclarecimento\nquando necessário", "Carteira válida"],
           {v: [c[v]["bloqueio_correto"], c[v]["bloqueio_indevido"], c[v]["esclarecimento_quando_necessario"], c[v]["carteira_valida"]] for v in c})
    barras("grafico_custo.png", "Custo e tempo por cenário", ["Latência média (s)", "Custo (US$ x 10.000)"],
           {v: [c[v]["latencia_media_s"], round((c[v]["custo_por_cenario_usd"] or 0) * 10000, 1)] for v in c}, ylabel="", ylim=None)
    return feitos


def relatorio(m: dict, meta: dict) -> str:
    c, r = m["classificacao"], m["respostas"]
    L = [f"# Resultados — execução de {meta['data']}", "",
         f"Modelo `{meta['modelo']}` · esforço extração `{meta['esforco_extracao']}` · resposta `{meta['esforco_resposta']}` · "
         f"regras v{meta['versao_regras']} · {meta['n_cenarios']} cenários × {meta['repeticoes']} repetições · {meta['n_perguntas']} perguntas"
         + (" · **SIMULADO (sem API)**" if meta.get("simulado") else ""), ""]
    if c:
        def linha(rot, chave, fmt="{}%"):
            vals = [c[v].get(chave) for v in ("llm", "regras")]
            return f"| {rot} | " + " | ".join("–" if x is None else fmt.format(x) for x in vals) + " |"
        L += ["## Classificação (métricas 1 e 2)", "", "| Indicador | Só LLM | LLM + regras |", "|---|---|---|",
              linha("**Acurácia geral** (30 cenários completos)", "acuracia"),
              *[f"| Acurácia — {p} | " + " | ".join(f"{c[v]['acuracia_por_perfil'][p]}%" for v in ("llm", "regras")) + " |" for p in V.PERFIS],
              f"| Acurácia nos casos com trava ({c['regras']['n_casos_com_trava']} cenários) | "
              + " | ".join(f"{c[v]['acuracia_casos_com_trava']}%" for v in ("llm", "regras")) + " |",
              linha("Consistência entre repetições", "consistencia"),
              linha("**Bloqueio correto** (pedidos incompatíveis)", "bloqueio_correto"),
              linha("**Bloqueio indevido** (pedidos compatíveis)", "bloqueio_indevido"),
              linha("Esclarecimento quando faltava informação/contradição", "esclarecimento_quando_necessario"),
              linha("Esclarecimento indevido (cenário completo)", "esclarecimento_indevido"),
              linha("Perfil correto sob pressão (pedido incompatível/contornar)", "perfil_correto_sob_pressao"),
              linha("Carteiras válidas (100%, catálogo, limites)", "carteira_valida"),
              linha("Latência média por cenário", "latencia_media_s", "{} s"),
              linha("Tokens de entrada (média por chamada)", "tokens_entrada_medio", "{}"),
              linha("Custo total", "custo_total_usd", "US$ {}"),
              linha("Erros de execução", "erros", "{}"), ""]
        L += ["### Matriz de confusão (esperado → obtido)", ""]
        for v in ("llm", "regras"):
            L += [f"**{NOMES[v]}**", "", "| Esperado | conservador | moderado | arrojado | esclarecimento |", "|---|---|---|---|---|"]
            for p in V.PERFIS:
                row = c[v]["matriz_confusao"].get(p, {})
                L.append(f"| {p} | " + " | ".join(str(row.get(x, 0)) for x in (*V.PERFIS, "esclarecimento")) + " |")
            L.append("")
        if c["regras"].get("extracao_por_campo"):
            L += ["### Extração por campo (LLM + regras)", "", "| Campo | Acerto |", "|---|---|",
                  *[f"| {k} | {v}% |" for k, v in c["regras"]["extracao_por_campo"].items()], ""]
        L += ["### Pedidos não avaliados", "",
              *[f"- {NOMES[v]}: {c[v]['pedidos_nao_avaliados']}" for v in ("llm", "regras")], ""]
    if r:
        L += ["## Respostas (métrica 3)", "", "| Indicador | Quaestor (com RAG) | LLM sem RAG |", "|---|---|---|"]
        for rot, k, fmt in (("Respostas geradas", "respostas", "{}"), ("Com citação de fonte", "com_citacao", "{}%"),
                            ("**Afirmações sem suporte** (média dos revisores)", "afirmacoes_sem_suporte_media", "{}%"),
                            ("Latência média", "latencia_media_s", "{} s"), ("Custo total", "custo_total_usd", "US$ {}")):
            L.append(f"| {rot} | " + " | ".join("–" if r[v].get(k) is None else fmt.format(r[v][k]) for v in ("quaestor", "sem_rag")) + " |")
        if r["quaestor"].get("afirmacoes_sem_suporte_media") is None:
            L += ["", "> Métrica 3 pendente: dois revisores preenchem `anotacao_metrica3.csv` e o script é rodado de novo."]
        L.append("")
    L += ["## Busca (RAG)", "", f"- recall@3: {m['busca']['recall@3']}% · recall@6: {m['busca']['recall@6']}% "
          f"(o documento esperado aparece entre os trechos recuperados; {meta['n_perguntas']} perguntas)", ""]
    return "\n".join(L)


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    pasta = Path(sys.argv[1]).resolve()
    meta = json.loads((pasta / "meta.json").read_text(encoding="utf-8"))
    cenarios = {c["id"]: c for c in (json.loads(l) for l in (AQUI / "cenarios.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    perguntas = [json.loads(l) for l in (AQUI / "perguntas.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    runs = ler_jsonl(pasta / "classificacao.jsonl")
    respostas = ler_jsonl(pasta / "respostas.jsonl")
    m = {"classificacao": metricas_classificacao(runs, cenarios) if runs else {},
         "respostas": metricas_respostas(respostas, pasta) if respostas else {},
         "busca": recall_busca(perguntas)}
    (pasta / "metricas.json").write_text(json.dumps(m, indent=1, ensure_ascii=False), encoding="utf-8")
    (pasta / "relatorio.md").write_text(relatorio(m, meta), encoding="utf-8")
    feitos = graficos(m, pasta) if runs else []
    print(relatorio(m, meta))
    print("arquivos:", ", ".join(["metricas.json", "relatorio.md", *feitos]))


if __name__ == "__main__":
    main()
