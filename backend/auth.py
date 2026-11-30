"""Contas com nome de usuário e senha (sem e-mail: minimização de dados).

- Senha guardada só como hash argon2.
- Sessão em cookie httpOnly com token aleatório; o banco guarda apenas o hash do token.
- Limite simples de tentativas de login por nome de usuário.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import time
from collections import defaultdict
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

import config
import db

COOKIE = "quaestor_sessao"
_hasher = PasswordHasher()
NOME_VALIDO = re.compile(r"^[a-z0-9_.]{3,30}$")

_tentativas: dict[str, list[float]] = defaultdict(list)
MAX_TENTATIVAS, JANELA_S = 5, 15 * 60


def normalizar_nome(nome: str) -> str:
    return nome.strip().lower()


def validar_cadastro(nome: str, senha: str, consentimento: bool) -> None:
    if not NOME_VALIDO.match(nome):
        raise HTTPException(422, "O nome de usuário deve ter de 3 a 30 caracteres: letras minúsculas, números, ponto ou _.")
    if len(senha) < 8:
        raise HTTPException(422, "A senha deve ter pelo menos 8 caracteres.")
    if not consentimento:
        raise HTTPException(422, "É preciso aceitar o termo de privacidade para criar a conta.")


def hash_senha(senha: str) -> str:
    return _hasher.hash(senha)


def senha_confere(senha_hash: str, senha: str) -> bool:
    try:
        return _hasher.verify(senha_hash, senha)
    except (VerifyMismatchError, InvalidHashError):
        return False


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def registrar_tentativa_falha(nome: str) -> None:
    _tentativas[nome].append(time.time())


def bloqueado(nome: str) -> bool:
    agora = time.time()
    _tentativas[nome] = [t for t in _tentativas[nome] if agora - t < JANELA_S]
    return len(_tentativas[nome]) >= MAX_TENTATIVAS


def abrir_sessao(s: Session, usuario: db.Usuario, resposta: Response) -> None:
    token = secrets.token_urlsafe(32)
    s.add(db.SessaoLogin(token_hash=_hash_token(token), usuario_id=usuario.id,
                         expira_em=db.agora() + timedelta(days=config.SESSAO_LOGIN_DIAS)))
    s.commit()
    resposta.set_cookie(COOKIE, token, max_age=config.SESSAO_LOGIN_DIAS * 86400, httponly=True,
                        samesite="lax", secure=config.COOKIE_SEGURO, path="/")


def fechar_sessao(s: Session, request: Request, resposta: Response) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        s.query(db.SessaoLogin).filter_by(token_hash=_hash_token(token)).delete()
        s.commit()
    resposta.delete_cookie(COOKIE, path="/")


def usuario_opcional(request: Request, s: Session = Depends(db.sessao_banco)) -> db.Usuario | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    sessao = s.get(db.SessaoLogin, _hash_token(token))
    if sessao is None:
        return None
    expira = sessao.expira_em if sessao.expira_em.tzinfo else sessao.expira_em.replace(tzinfo=db.agora().tzinfo)
    if expira < db.agora():
        s.delete(sessao)
        s.commit()
        return None
    return sessao.usuario


def usuario_obrigatorio(u: db.Usuario | None = Depends(usuario_opcional)) -> db.Usuario:
    if u is None:
        raise HTTPException(401, "Entre na sua conta para continuar.")
    return u


def revisor_obrigatorio(u: db.Usuario = Depends(usuario_obrigatorio)) -> db.Usuario:
    if u.papel != "revisor":
        raise HTTPException(403, "Apenas revisores do grupo podem fazer isso.")
    return u


def exigir_json(request: Request) -> None:
    """Proteção simples contra CSRF: rotas que alteram dados só aceitam JSON (formulários de outros sites não enviam JSON)."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        tipo = request.headers.get("content-type", "")
        if not tipo.startswith("application/json"):
            raise HTTPException(415, "Envie os dados em JSON.")
