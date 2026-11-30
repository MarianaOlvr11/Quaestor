"""Memória por usuário e sugestões de conteúdo.

Memórias são fatos que o próprio usuário contou (objetivos, situação, preferências).
Elas personalizam as conversas, mas não são fontes: o usuário pode ver e apagar todas.

Sugestões são informações novas sobre investimentos ditas pelo usuário. Elas NÃO entram
na base de conteúdo: ficam pendentes até um revisor do grupo avaliar.
"""
from __future__ import annotations

import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

import config
import db

# dados que nunca devem ser guardados, mesmo que o modelo os extraia por engano
SENSIVEIS = [
    re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"),                 # CPF
    re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"),          # CNPJ
    re.compile(r"\b(?:\d[ -]?){13,19}\b"),                           # cartão / conta longa
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),                          # e-mail
    re.compile(r"\(?\b\d{2}\)?\s?9?\d{4}-?\d{4}\b"),                 # telefone
    re.compile(r"\b(senha|password|pin|token|agência|agencia|conta corrente)\b", re.I),
]


def sensivel(texto: str) -> bool:
    return any(p.search(texto) for p in SENSIVEIS)


def _chave(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()


def carregar(s: Session, usuario_id: str) -> list[str]:
    linhas = s.scalars(select(db.Memoria.texto).where(db.Memoria.usuario_id == usuario_id)
                       .order_by(db.Memoria.id.desc()).limit(config.MAX_MEMORIAS)).all()
    return list(reversed(linhas))


def salvar(s: Session, usuario_id: str, fatos: list[str], conversa_id: str | None) -> list[str]:
    """Guarda fatos novos (sem dados sensíveis e sem repetir). Devolve os que foram salvos."""
    existentes = {_chave(t) for t in s.scalars(select(db.Memoria.texto).where(db.Memoria.usuario_id == usuario_id))}
    salvos = []
    for fato in fatos:
        fato = " ".join(fato.split())[:300]
        if len(fato) < 8 or sensivel(fato) or _chave(fato) in existentes:
            continue
        s.add(db.Memoria(usuario_id=usuario_id, texto=fato, conversa_id=conversa_id))
        existentes.add(_chave(fato))
        salvos.append(fato)
    return salvos


def registrar_sugestao(s: Session, usuario_id: str | None, texto: str) -> db.Sugestao | None:
    texto = " ".join(texto.split())[:2000]
    if len(texto) < 10 or sensivel(texto):
        return None
    sug = db.Sugestao(usuario_id=usuario_id, texto=texto)
    s.add(sug)
    return sug
