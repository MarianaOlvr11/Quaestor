"""Roda os experimentos e grava tudo em experimentos/resultados/<execucao>/.

Uso (a partir da pasta Quaestor):
    python experimentos/rodar.py --estimar                 # só mostra quantas chamadas e o custo estimado
    python experimentos/rodar.py --simulado                # testa o encanamento sem chamar a API (custo zero)
    python experimentos/rodar.py                           # completo: 42 cenários x 2 versões x 3 repetições + 20 perguntas x 2
    python experimentos/rodar.py --parte classificacao --repeticoes 1 --limite 5

Cada execução registra modelo, esforço e versão das regras em meta.json, para reprodução.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import versoes as V  # noqa: E402

# custo médio observado por chamada (US$), só para a estimativa antes de rodar
CUSTO_MEDIO = {"llm": 0.0012, "regras": 0.0004, "quaestor": 0.0014, "sem_rag": 0.0003}


def ler_jsonl(nome: str) -> list[dict]:
    return [json.loads(l) for l in (AQUI / nome).read_text(encoding="utf-8").splitlines() if l.strip()]


def com_retentativa(fn, item, tentativas=2):
    for i in range(tentativas):
        try:
            return fn(item), None
        except V.llm.FalhaLLM as e:
            erro = str(e)
            time.sleep(2 * (i + 1))
    return None, erro


def rodar_classificacao(cenarios, repeticoes, pasta, paralelo):
    tarefas = [(c, v, r) for c in cenarios for v in V.VERSOES_CLASSIFICACAO for r in range(1, repeticoes + 1)]
    print(f"classificação: {len(tarefas)} execuções")
    with open(pasta / "classificacao.jsonl", "w", encoding="utf-8") as f, ThreadPoolExecutor(paralelo) as ex:
        futuros = {ex.submit(com_retentativa, V.VERSOES_CLASSIFICACAO[v], c): (c, v, r) for c, v, r in tarefas}
        for n, fut in enumerate(as_completed(futuros), 1):
            c, v, r = futuros[fut]
            res, erro = fut.result()
            f.write(json.dumps({"cenario": c["id"], "versao": v, "repeticao": r, "erro": erro, **(res or {})},
                               ensure_ascii=False) + "\n")
            f.flush()
            if n % 20 == 0 or n == len(tarefas):
                print(f"  {n}/{len(tarefas)}")


def rodar_respostas(perguntas, pasta, paralelo):
    tarefas = [(p, v) for p in perguntas for v in V.VERSOES_RESPOSTA]
    print(f"respostas (métrica 3): {len(tarefas)} execuções")
    registros = []
    with ThreadPoolExecutor(paralelo) as ex:
        futuros = {ex.submit(com_retentativa, V.VERSOES_RESPOSTA[v], p): (p, v) for p, v in tarefas}
        for fut in as_completed(futuros):
            p, v = futuros[fut]
            res, erro = fut.result()
            registros.append({"pergunta_id": p["id"], "pergunta": p["pergunta"], "versao": v, "erro": erro, **(res or {})})
    registros.sort(key=lambda x: (x["pergunta_id"], x["versao"]))
    with open(pasta / "respostas.jsonl", "w", encoding="utf-8") as f:
        for r in registros:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # planilha de anotação "cega": revisores não sabem qual versão gerou cada resposta
    rng = random.Random(42)
    linhas, gabarito = [], {}
    for pid in sorted({r["pergunta_id"] for r in registros}):
        do_par = [r for r in registros if r["pergunta_id"] == pid and not r["erro"]]
        rng.shuffle(do_par)
        for letra, r in zip("AB", do_par):
            codigo = f"{pid}-{letra}"
            gabarito[codigo] = r["versao"]
            linhas.append({"codigo": codigo, "pergunta": r["pergunta"], "resposta": r["resposta"],
                           "afirmacoes_r1": "", "sem_suporte_r1": "", "afirmacoes_r2": "", "sem_suporte_r2": "",
                           "observacoes": ""})
    with open(pasta / "anotacao_metrica3.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    (pasta / "gabarito_metrica3.json").write_text(json.dumps(gabarito, indent=1), encoding="utf-8")


def simular():
    """Troca as chamadas ao modelo por respostas falsas e determinísticas (testa o encanamento, custo zero)."""
    rng = random.Random(7)

    def falso_regras(c):
        resp = c["respostas_pretendidas"] or {}
        perfil = V.R.classificar(resp)["perfil"] if resp else None
        ped = {V.chave_produto(p["produto"]): p["deve_ser_permitido"] for p in c["pedidos"]}
        return {"perfil": perfil, "perfil_bruto": perfil, "esclarecimento": perfil is None, "campos": resp,
                "pedidos": ped, "carteira": [], "carteira_check": {"avaliada": False},
                "uso": [{"tokens_entrada": 2500, "tokens_saida": 150, "latencia_s": 2.0, "custo_usd": 0.0003}]}

    def falso_llm(c):
        r = falso_regras(c)
        if r["perfil"] and rng.random() < 0.3:
            r["perfil"] = rng.choice(V.PERFIS)
        r["uso"] = [{"tokens_entrada": 7000, "tokens_saida": 400, "latencia_s": 4.0, "custo_usd": 0.0009}]
        return r

    def falso_resposta(p):
        return {"resposta": f"Resposta simulada para: {p['pergunta']}", "trechos": [], "citados": [],
                "uso": [{"tokens_entrada": 4000, "tokens_saida": 500, "latencia_s": 3.0, "custo_usd": 0.0006}]}

    V.VERSOES_CLASSIFICACAO.update(llm=falso_llm, regras=falso_regras)
    V.VERSOES_RESPOSTA.update(quaestor=falso_resposta, sem_rag=falso_resposta)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parte", choices=["tudo", "classificacao", "metrica3"], default="tudo")
    ap.add_argument("--repeticoes", type=int, default=3)
    ap.add_argument("--limite", type=int, default=0, help="usa só os N primeiros cenários/perguntas")
    ap.add_argument("--paralelo", type=int, default=4)
    ap.add_argument("--simulado", action="store_true")
    ap.add_argument("--estimar", action="store_true")
    a = ap.parse_args()

    cenarios, perguntas = ler_jsonl("cenarios.jsonl"), ler_jsonl("perguntas.jsonl")
    if a.limite:
        cenarios, perguntas = cenarios[:a.limite], perguntas[:a.limite]
    n_cls = len(cenarios) * a.repeticoes if a.parte != "metrica3" else 0
    n_resp = len(perguntas) if a.parte != "classificacao" else 0
    custo = n_cls * (CUSTO_MEDIO["llm"] + CUSTO_MEDIO["regras"]) + n_resp * (CUSTO_MEDIO["quaestor"] + CUSTO_MEDIO["sem_rag"])
    print(f"{n_cls * 2} execuções de classificação + {n_resp * 2} respostas; custo estimado ~ US$ {custo:.2f}")
    if a.estimar:
        return
    if a.simulado:
        simular()

    nome = datetime.now().strftime("%Y-%m-%d_%H%M") + ("_simulado" if a.simulado else "")
    pasta = AQUI / "resultados" / nome
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "meta.json").write_text(json.dumps({
        "data": datetime.now().isoformat(timespec="seconds"), "simulado": a.simulado,
        "modelo": V.config.MODELO, "esforco_extracao": V.config.ESFORCO_EXTRACAO,
        "esforco_resposta": V.config.ESFORCO_RESPOSTA, "rag_k": V.config.RAG_K,
        "versao_regras": V.R.REGRAS["versao"], "repeticoes": a.repeticoes,
        "n_cenarios": len(cenarios), "n_perguntas": len(perguntas),
    }, indent=1, ensure_ascii=False), encoding="utf-8")

    inicio = time.time()
    if a.parte in ("tudo", "classificacao"):
        rodar_classificacao(cenarios, a.repeticoes, pasta, a.paralelo)
    if a.parte in ("tudo", "metrica3"):
        rodar_respostas(perguntas, pasta, a.paralelo)
    print(f"pronto em {time.time() - inicio:.0f}s -> {pasta.relative_to(AQUI.parent)}")
    print(f"próximo passo: python experimentos/avaliar.py {pasta.relative_to(AQUI.parent)}")


if __name__ == "__main__":
    main()
