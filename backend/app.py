"""API do Quaestor (FastAPI). Serve a rota /api/chat, as rotas de conta e a interface em frontend/.

Rodar (dentro de backend/):  uvicorn app:app --reload
"""
from __future__ import annotations

import logging
import threading
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import auth
import config
import db
import llm
import memoria
import pipeline
import rag
import regras as R
from rotas import conta, conversas, sugestoes

log = logging.getLogger("quaestor")


@asynccontextmanager
async def ciclo_de_vida(_app: FastAPI):
    erros = R.validar_configuracao()
    if erros:
        raise RuntimeError("regras.json/catalogo.json inconsistentes: " + "; ".join(erros))
    db.criar_tabelas()
    log.info("Quaestor: %d trechos indexados, modelo %s, banco %s",
             len(rag.indice().trechos), config.MODELO, db.motor.url.get_backend_name())
    yield


app = FastAPI(title="Quaestor", version="0.2", lifespan=ciclo_de_vida)
app.include_router(conta.rotas)
app.include_router(conversas.rotas)
app.include_router(sugestoes.rotas)
_trava = threading.Lock()  # uma mensagem por vez por processo (sessões anônimas ficam em memória)


class Pedido(BaseModel):
    session_id: str = Field(default_factory=lambda: uuid.uuid4().hex, max_length=64)
    conversa_id: str | None = Field(default=None, max_length=32)
    message: str = Field(min_length=1, max_length=config.MAX_MENSAGEM)


@app.get("/api/health")
def saude() -> dict:
    return {"ok": True, "modelo": config.MODELO, "trechos": len(rag.indice().trechos),
            "versao_regras": R.REGRAS["versao"], "banco": db.motor.url.get_backend_name()}


def _limpar(saida: dict) -> dict:
    saida.pop("_debug", None)
    saida.pop("_memoria", None)
    return saida


def _chat_anonimo(p: Pedido):
    sessao = pipeline.obter_sessao(p.session_id)
    try:
        return _limpar(pipeline.processar(sessao, p.message.strip()))
    except llm.FalhaLLM as e:
        # desfaz a mensagem para o usuário poder tentar de novo, sem resposta inventada
        if sessao.historico and sessao.historico[-1]["role"] == "user":
            sessao.historico.pop()
        log.warning("falha no LLM: %s", e)
        return JSONResponse(status_code=503, content={"erro": str(e)})


def _chat_logado(p: Pedido, u: db.Usuario, s: Session):
    mensagem = p.message.strip()
    conversa = conversas.obter_conversa(s, u, p.conversa_id) if p.conversa_id else None
    historico = []
    if conversa:
        historico = [{"role": m.papel, "content": m.conteudo} for m in conversa.mensagens][-config.MAX_HISTORICO:]
    perfil = s.get(db.Perfil, u.id)
    sessao = pipeline.Sessao(id=conversa.id if conversa else u.id, historico=historico,
                             respostas=dict(perfil.respostas) if perfil else {})
    try:
        saida = pipeline.processar(sessao, mensagem, memorias=memoria.carregar(s, u.id), logado=True)
    except llm.FalhaLLM as e:
        log.warning("falha no LLM: %s", e)
        return JSONResponse(status_code=503, content={"erro": str(e)})

    # só grava depois que o modelo respondeu: uma falha não deixa conversa pela metade
    if conversa is None:
        conversa = db.Conversa(usuario_id=u.id, titulo=mensagem[:60] + ("…" if len(mensagem) > 60 else ""))
        s.add(conversa)
        s.flush()
    s.add(db.Mensagem(conversa_id=conversa.id, papel="user", conteudo=mensagem))
    s.add(db.Mensagem(conversa_id=conversa.id, papel="assistant", conteudo=saida["reply"],
                      citacoes=saida["citations"]))
    conversa.atualizada_em = db.agora()
    conversa.ultimo_estado = {"perfil": saida["perfil"], "carteira": saida["carteira"]}
    if perfil is None:
        s.add(db.Perfil(usuario_id=u.id, respostas=sessao.respostas))
    else:
        perfil.respostas, perfil.atualizado_em = dict(sessao.respostas), db.agora()
    novas = memoria.salvar(s, u.id, saida["_memoria"]["fatos"], conversa.id)
    if saida["_memoria"]["sugestao"]:
        memoria.registrar_sugestao(s, u.id, saida["_memoria"]["sugestao"])
    s.commit()

    saida = _limpar(saida)
    saida["conversa_id"] = conversa.id
    saida["memorias_novas"] = novas
    return saida


@app.post("/api/chat", dependencies=[Depends(auth.exigir_json)])
def chat(p: Pedido, u: db.Usuario | None = Depends(auth.usuario_opcional), s: Session = Depends(db.sessao_banco)):
    with _trava:
        if u is None:
            if p.conversa_id:
                raise HTTPException(401, "Sua sessão expirou. Entre de novo para continuar esta conversa.")
            return _chat_anonimo(p)
        return _chat_logado(p, u, s)


# A interface fica por último para não sobrepor as rotas /api.
app.mount("/", StaticFiles(directory=config.FRONTEND, html=True), name="frontend")
