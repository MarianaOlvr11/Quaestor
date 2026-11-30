"""Cadastro, login, memórias, perfil salvo e direitos do usuário (exportar e excluir dados)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

import auth
import config
import db
import regras as R

rotas = APIRouter(prefix="/api", dependencies=[Depends(auth.exigir_json)])


class Cadastro(BaseModel):
    nome_usuario: str = Field(max_length=30)
    senha: str = Field(max_length=200)
    consentimento: bool = False


class Login(BaseModel):
    nome_usuario: str = Field(max_length=30)
    senha: str = Field(max_length=200)


class ConfirmacaoSenha(BaseModel):
    senha: str = Field(max_length=200)


def _info(u: db.Usuario) -> dict:
    return {"logado": True, "nome_usuario": u.nome_usuario, "papel": u.papel,
            "perfil_salvo": bool(u.perfil and u.perfil.respostas)}


@rotas.post("/auth/cadastro", status_code=201)
def cadastrar(dados: Cadastro, resposta: Response, s: Session = Depends(db.sessao_banco)):
    nome = auth.normalizar_nome(dados.nome_usuario)
    auth.validar_cadastro(nome, dados.senha, dados.consentimento)
    if s.scalar(select(db.Usuario).where(db.Usuario.nome_usuario == nome)):
        raise HTTPException(409, "Esse nome de usuário já existe.")
    u = db.Usuario(nome_usuario=nome, senha_hash=auth.hash_senha(dados.senha),
                   consentiu_em=db.agora(), versao_termo=config.VERSAO_TERMO)
    s.add(u)
    s.commit()
    auth.abrir_sessao(s, u, resposta)
    return _info(u)


@rotas.post("/auth/entrar")
def entrar(dados: Login, resposta: Response, s: Session = Depends(db.sessao_banco)):
    nome = auth.normalizar_nome(dados.nome_usuario)
    if auth.bloqueado(nome):
        raise HTTPException(429, "Muitas tentativas. Espere alguns minutos e tente de novo.")
    u = s.scalar(select(db.Usuario).where(db.Usuario.nome_usuario == nome))
    if u is None or not auth.senha_confere(u.senha_hash, dados.senha):
        auth.registrar_tentativa_falha(nome)
        raise HTTPException(401, "Nome de usuário ou senha incorretos.")
    auth.abrir_sessao(s, u, resposta)
    return _info(u)


@rotas.post("/auth/sair")
def sair(request: Request, resposta: Response, s: Session = Depends(db.sessao_banco)):
    auth.fechar_sessao(s, request, resposta)
    return {"logado": False}


@rotas.get("/auth/eu")
def eu(u: db.Usuario | None = Depends(auth.usuario_opcional)):
    return _info(u) if u else {"logado": False}


# ---------- memórias ----------

@rotas.get("/memorias")
def listar_memorias(u: db.Usuario = Depends(auth.usuario_obrigatorio), s: Session = Depends(db.sessao_banco)):
    linhas = s.scalars(select(db.Memoria).where(db.Memoria.usuario_id == u.id).order_by(db.Memoria.id.desc())).all()
    return [{"id": m.id, "texto": m.texto, "criada_em": m.criada_em.isoformat()} for m in linhas]


@rotas.delete("/memorias/{memoria_id}")
def apagar_memoria(memoria_id: int, u: db.Usuario = Depends(auth.usuario_obrigatorio),
                   s: Session = Depends(db.sessao_banco)):
    n = s.execute(delete(db.Memoria).where(db.Memoria.id == memoria_id, db.Memoria.usuario_id == u.id)).rowcount
    s.commit()
    if not n:
        raise HTTPException(404, "Memória não encontrada.")
    return {"ok": True}


@rotas.delete("/memorias")
def apagar_todas_memorias(u: db.Usuario = Depends(auth.usuario_obrigatorio), s: Session = Depends(db.sessao_banco)):
    s.execute(delete(db.Memoria).where(db.Memoria.usuario_id == u.id))
    s.commit()
    return {"ok": True}


# ---------- perfil salvo ----------

@rotas.delete("/perfil")
def esquecer_perfil(u: db.Usuario = Depends(auth.usuario_obrigatorio), s: Session = Depends(db.sessao_banco)):
    s.execute(delete(db.Perfil).where(db.Perfil.usuario_id == u.id))
    s.commit()
    return {"ok": True}


# ---------- direitos do usuário ----------

@rotas.get("/conta/dados")
def exportar_dados(u: db.Usuario = Depends(auth.usuario_obrigatorio)):
    """Tudo o que o Quaestor guarda sobre o usuário (portabilidade)."""
    return {
        "conta": {"nome_usuario": u.nome_usuario, "criado_em": u.criado_em.isoformat(),
                  "consentiu_em": u.consentiu_em.isoformat(), "versao_termo": u.versao_termo},
        "perfil": {R.CRITERIOS[c]["nome"]: R._opcao(c, v)["rotulo"]
                   for c, v in (u.perfil.respostas if u.perfil else {}).items()},
        "memorias": [m.texto for m in u.memorias],
        "sugestoes": [{"texto": x.texto, "status": x.status} for x in u.sugestoes],
        "conversas": [{"titulo": c.titulo, "criada_em": c.criada_em.isoformat(),
                       "mensagens": [{"papel": m.papel, "conteudo": m.conteudo} for m in c.mensagens]}
                      for c in u.conversas],
    }


@rotas.delete("/conta")
def excluir_conta(dados: ConfirmacaoSenha, request: Request, resposta: Response,
                  u: db.Usuario = Depends(auth.usuario_obrigatorio), s: Session = Depends(db.sessao_banco)):
    if not auth.senha_confere(u.senha_hash, dados.senha):
        raise HTTPException(401, "Senha incorreta.")
    s.delete(s.merge(u))  # apaga conversas, mensagens, perfil, memórias, sugestões e sessões (cascata)
    s.commit()
    resposta.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}
