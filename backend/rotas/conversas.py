"""Histórico de conversas do usuário logado."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

import auth
import db

rotas = APIRouter(prefix="/api/conversas", dependencies=[Depends(auth.exigir_json)])


def obter_conversa(s: Session, u: db.Usuario, conversa_id: str) -> db.Conversa:
    c = s.get(db.Conversa, conversa_id)
    if c is None or c.usuario_id != u.id:
        raise HTTPException(404, "Conversa não encontrada.")
    return c


@rotas.get("")
def listar(u: db.Usuario = Depends(auth.usuario_obrigatorio), s: Session = Depends(db.sessao_banco)):
    linhas = s.scalars(select(db.Conversa).where(db.Conversa.usuario_id == u.id)
                       .order_by(db.Conversa.atualizada_em.desc()).limit(50)).all()
    return [{"id": c.id, "titulo": c.titulo, "atualizada_em": c.atualizada_em.isoformat()} for c in linhas]


@rotas.get("/{conversa_id}")
def abrir(conversa_id: str, u: db.Usuario = Depends(auth.usuario_obrigatorio), s: Session = Depends(db.sessao_banco)):
    c = obter_conversa(s, u, conversa_id)
    return {
        "id": c.id,
        "titulo": c.titulo,
        "mensagens": [{"role": m.papel, "content": m.conteudo, "citations": m.citacoes or []} for m in c.mensagens],
        "estado": c.ultimo_estado,
    }


@rotas.delete("/{conversa_id}")
def apagar(conversa_id: str, u: db.Usuario = Depends(auth.usuario_obrigatorio), s: Session = Depends(db.sessao_banco)):
    s.delete(obter_conversa(s, u, conversa_id))
    s.commit()
    return {"ok": True}
