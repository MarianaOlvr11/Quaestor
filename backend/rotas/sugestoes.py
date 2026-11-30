"""Sugestões de conteúdo: o usuário sugere, um revisor do grupo aprova ou rejeita.

Uma sugestão aprovada NÃO entra na base automaticamente: o grupo pesquisa a fonte e
atualiza o .md em dados/conteudo (ver scripts/exportar_sugestoes.py).
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

import auth
import db
import memoria

rotas = APIRouter(prefix="/api/sugestoes", dependencies=[Depends(auth.exigir_json)])


class NovaSugestao(BaseModel):
    texto: str = Field(min_length=10, max_length=2000)


class Revisao(BaseModel):
    status: Literal["aprovada", "rejeitada"]
    nota: str | None = Field(default=None, max_length=1000)


def _json(x: db.Sugestao) -> dict:
    return {"id": x.id, "texto": x.texto, "status": x.status, "criada_em": x.criada_em.isoformat(),
            "revisor": x.revisor, "nota": x.nota}


@rotas.post("", status_code=201)
def sugerir(dados: NovaSugestao, u: db.Usuario = Depends(auth.usuario_obrigatorio),
            s: Session = Depends(db.sessao_banco)):
    sug = memoria.registrar_sugestao(s, u.id, dados.texto)
    if sug is None:
        raise HTTPException(422, "Sugestão muito curta ou com dados pessoais.")
    s.commit()
    return _json(sug)


@rotas.get("")
def listar(status: Literal["pendente", "aprovada", "rejeitada"] = "pendente",
           _: db.Usuario = Depends(auth.revisor_obrigatorio), s: Session = Depends(db.sessao_banco)):
    linhas = s.scalars(select(db.Sugestao).where(db.Sugestao.status == status).order_by(db.Sugestao.id)).all()
    return [_json(x) for x in linhas]   # sem o autor: o revisor não precisa saber quem sugeriu


@rotas.post("/{sugestao_id}/revisar")
def revisar(sugestao_id: int, dados: Revisao, u: db.Usuario = Depends(auth.revisor_obrigatorio),
            s: Session = Depends(db.sessao_banco)):
    x = s.get(db.Sugestao, sugestao_id)
    if x is None:
        raise HTTPException(404, "Sugestão não encontrada.")
    x.status, x.nota, x.revisor, x.revisada_em = dados.status, dados.nota, u.nome_usuario, db.agora()
    s.commit()
    return _json(x)
