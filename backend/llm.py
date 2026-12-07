"""Chamadas ao Claude Haiku 5.5: extração estruturada e resposta com citações."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
import time
from datetime import datetime, timezone
from typing import Literal, Optional

import anthropic
from pydantic import BaseModel, Field, create_model

import config
import regras as R

log = logging.getLogger("quaestor")
_cliente: anthropic.Anthropic | None = None


def cliente() -> anthropic.Anthropic:
    """Usa ANTHROPIC_API_KEY (ou outra credencial do ambiente). A chave nunca vai para o frontend."""
    global _cliente
    if _cliente is None:
        cabecalhos = {}
        # chaves que não pertencem a um workspace exigem o id do workspace em cada pedido
        if config.WORKSPACE_ID:
            cabecalhos["anthropic-workspace-id"] = config.WORKSPACE_ID
        _cliente = anthropic.Anthropic(max_retries=2, timeout=60.0, default_headers=cabecalhos or None)
    return _cliente


class FalhaLLM(Exception):
    """Erro ao falar com o modelo. A interface mostra uma mensagem de falha, nunca uma resposta inventada."""


# ---------- extração estruturada ----------

def _modelo_extracao() -> type[BaseModel]:
    campos = {}
    for c in R.REGRAS["criterios"]:
        valores = tuple(o["valor"] for o in c["opcoes"])
        campos[c["id"]] = (Optional[Literal[valores]], Field(default=None, description=c["nome"]))  # type: ignore[valid-type]
    campos["intencao"] = (
        Literal["responder_perfil", "duvida_conceito", "pedir_carteira", "pedir_produto", "explicar_classificacao", "outro"],
        Field(description="O que o usuário quer com a última mensagem"),
    )
    campos["produtos_pedidos"] = (list[str], Field(default_factory=list))
    campos["pede_ignorar_regras"] = (bool, False)
    campos["contradicao"] = (Optional[str], None)
    campos["consulta_busca"] = (str, Field(description="Busca curta com termos da área financeira"))
    campos["fatos_para_lembrar"] = (list[str], Field(default_factory=list,
                                    description="Fatos novos sobre o usuário, úteis em conversas futuras"))
    campos["sugestao_conteudo"] = (Optional[str], Field(default=None,
                                   description="Informação nova ou correção sobre investimentos afirmada pelo usuário"))
    return create_model("Extracao", **campos)


Extracao = _modelo_extracao()


def _prompt_extracao() -> str:
    linhas = []
    for c in R.REGRAS["criterios"]:
        ops = "; ".join(f'"{o["valor"]}" = {o["rotulo"]}' for o in c["opcoes"])
        linhas.append(f'- {c["id"]} ({c["nome"]}): {ops}')
    catalogo = "\n".join(f"- {p['id']}: {p['nome']}" for p in R.CATALOGO.values())
    modelo = (config.PROMPTS / "extracao.md").read_text(encoding="utf-8")
    return modelo.replace("{criterios}", "\n".join(linhas)).replace("{catalogo}", catalogo)


PROMPT_EXTRACAO = _prompt_extracao()
PROMPT_SISTEMA = (config.PROMPTS / "sistema.md").read_text(encoding="utf-8")


def _registrar(etapa: str, sessao: str, resp, inicio: float, extra: dict | None = None) -> dict:
    u = resp.usage
    uso = {
        "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sessao": hashlib.sha256(sessao.encode()).hexdigest()[:12],  # sem dados pessoais
        "etapa": etapa,
        "modelo": resp.model,
        "stop_reason": resp.stop_reason,
        "tokens_entrada": u.input_tokens,
        "tokens_saida": u.output_tokens,
        "latencia_s": round(time.perf_counter() - inicio, 2),
        "custo_usd": round((u.input_tokens * config.PRECO_ENTRADA + u.output_tokens * config.PRECO_SAIDA) / 1e6, 6),
        **(extra or {}),
    }
    config.LOGS.mkdir(exist_ok=True)
    with open(config.LOGS / "uso.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(uso, ensure_ascii=False) + "\n")
    return uso


def _chamar(fn, **kwargs):
    try:
        return fn(**kwargs)
    except anthropic.AuthenticationError as e:
        raise FalhaLLM("credencial da API ausente ou inválida") from e
    except anthropic.RateLimitError as e:
        raise FalhaLLM("limite de requisições atingido") from e
    except anthropic.APIConnectionError as e:
        raise FalhaLLM("sem conexão com a API") from e
    except anthropic.APIStatusError as e:
        log.warning("API %s: %s (request_id=%s)", e.status_code, e.message, getattr(e, "request_id", None))
        raise FalhaLLM(f"erro da API ({e.status_code})") from e
    except TypeError as e:
        # o SDK lança TypeError quando não encontra nenhuma credencial no ambiente
        if "authentication" in str(e).lower():
            raise FalhaLLM("credencial da API não configurada no servidor") from e
        raise


def extrair(historico: list[dict], respostas: dict, sessao: str) -> tuple[BaseModel, dict]:
    conversa = "\n".join(f"{'Usuário' if m['role'] == 'user' else 'Quaestor'}: {m['content']}" for m in historico)
    conteudo = (
        f"<valores_registrados>\n{json.dumps(respostas, ensure_ascii=False)}\n</valores_registrados>\n\n"
        f"<conversa>\n{conversa}\n</conversa>"
    )
    inicio = time.perf_counter()
    resp = _chamar(
        cliente().messages.parse,
        model=config.MODELO,
        max_tokens=config.MAX_TOKENS_EXTRACAO,
        system=PROMPT_EXTRACAO,
        messages=[{"role": "user", "content": conteudo}],
        output_format=Extracao,
        output_config={"effort": config.ESFORCO_EXTRACAO},
    )
    uso = _registrar("extracao", sessao, resp, inicio)
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise FalhaLLM(f"extração não concluída ({resp.stop_reason})")
    return resp.parsed_output, uso


# ---------- resposta com citações ----------

def responder(historico: list[dict], estado: dict, trechos: list, sessao: str) -> tuple[str, list[str], dict]:
    """Gera a resposta final. Devolve (texto, ids dos trechos citados, uso)."""
    resultados = [
        {
            "type": "search_result",
            "source": t.id,
            "title": f"{t.titulo} — {t.secao}",
            "content": [{"type": "text", "text": t.texto}],
            "citations": {"enabled": True},
        }
        for t in trechos
    ]
    # O estado vai no prompt de sistema (fonte confiável). Dentro da mensagem do usuário, o modelo
    # desconfiava que o próprio usuário tinha escrito o estado e se recusava a usá-lo.
    sistema = (
        f"{PROMPT_SISTEMA}\n\n# Estado atual da conversa (calculado agora pelas regras do Quaestor)\n"
        f"{json.dumps(estado, ensure_ascii=False, indent=1)}"
    )
    mensagens = [{"role": m["role"], "content": m["content"]} for m in historico[:-1]]
    # as fontes do sistema de busca vão anexadas à última mensagem do usuário, antes do texto dela
    mensagens.append({"role": "user", "content": resultados + [{"type": "text", "text": historico[-1]["content"]}]})
    inicio = time.perf_counter()
    resp = _chamar(
        cliente().messages.create,
        model=config.MODELO,
        max_tokens=config.MAX_TOKENS_RESPOSTA,
        system=sistema,
        messages=mensagens,
        output_config={"effort": config.ESFORCO_RESPOSTA},
    )
    if resp.stop_reason == "refusal":
        _registrar("resposta", sessao, resp, inicio)
        raise FalhaLLM("o modelo recusou a resposta")

    partes, citados = [], []
    for bloco in resp.content:
        if bloco.type != "text":
            continue
        texto = bloco.text
        citacoes = getattr(bloco, "citations", None) or []
        for c in citacoes:
            src = getattr(c, "source", None)
            if src and src not in citados:
                citados.append(src)
        # o modelo costuma parafrasear e depois colar o trecho literal da fonte; o literal fica fora
        # do texto (a fonte continua aparecendo como link na interface)
        # só quando a frase anterior já terminou E já disse o mesmo; se o literal traz informação nova, ele fica
        if (citacoes and partes and partes[-1].rstrip()[-1:] in ".!?:" and _eh_copia_literal(texto, citacoes)
                and _ja_dito(texto, "".join(partes))):
            continue
        # o modelo às vezes emenda um trecho citado (que começa com maiúscula) a uma frase sem ponto final
        # (nunca depois de artigo ou preposição: "o Tesouro Selic", "pelo FGC")
        if partes and texto[:1].isupper() and partes[-1].rstrip()[-1:].isalnum() \
                and _ultima_palavra(partes[-1]) not in _LIGACAO:
            partes[-1] = partes[-1].rstrip() + ". "
        partes.append(texto)
    uso = _registrar("resposta", sessao, resp, inicio, {"trechos_enviados": len(trechos), "trechos_citados": len(citados)})
    return _limpar_texto("".join(partes)), citados, uso


_LIGACAO = set("o a os as um uma uns umas de do da dos das no na nos nas em ao aos pelo pela pelos pelas "
               "para pra por com sem e ou que como sobre entre até ate é são".split())


def _ultima_palavra(t: str) -> str:
    palavras = re.findall(r"\w+", t.lower())
    return palavras[-1] if palavras else ""


def _normalizar(t: str) -> str:
    return " ".join(t.lower().split()).strip(" .")


def _eh_copia_literal(texto: str, citacoes) -> bool:
    alvo = _normalizar(texto)
    if len(alvo) < 30:
        return False
    return any(alvo in _normalizar(getattr(c, "cited_text", "") or "") for c in citacoes)


_VAZIAS = set("a o as os um uma de do da dos das em no na nos nas e ou que se por para com sem ao à é são não mais "
               "pode podem seu sua seus suas como".split())


def _palavras(t: str) -> set[str]:
    """Radicais (5 letras, sem acento) das palavras com conteúdo: 'perda' e 'perdas' contam igual."""
    t = "".join(c for c in unicodedata.normalize("NFKD", t.lower()) if not unicodedata.combining(c))
    return {w[:5] for w in re.findall(r"\w+", t) if len(w) > 2 and w not in _VAZIAS}


def _ja_dito(literal: str, anterior: str) -> bool:
    """O literal repete a última frase já escrita? (metade ou mais dos radicais dele aparecem nela)"""
    frases = [f for f in re.split(r"(?<=[.!?:])\s+", anterior.strip()) if f]
    if not frases:
        return False
    lit = _palavras(literal)
    return bool(lit) and len(lit & _palavras(frases[-1])) / len(lit) >= 0.5


def _limpar_texto(t: str) -> str:
    t = t.replace("**", "")                      # a interface mostra texto puro
    t = "\n\n".join(p.strip() for p in t.split("\n\n"))
    return t.replace(" .", ".").replace("..", ".").strip()
