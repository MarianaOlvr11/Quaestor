"""Banco de dados do Quaestor (SQLAlchemy 2.0). Postgres no Neon ou SQLite local.

Guarda só o necessário (minimização de dados): nome de usuário, hash da senha,
conversas, respostas do perfil, memórias e sugestões. Tudo é apagado em cascata
quando o usuário exclui a conta.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

import config


def agora() -> datetime:
    return datetime.now(timezone.utc)


def novo_id() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=novo_id)
    nome_usuario: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    senha_hash: Mapped[str] = mapped_column(String(255))
    papel: Mapped[str] = mapped_column(String(16), default="usuario")  # usuario | revisor
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    consentiu_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    versao_termo: Mapped[str] = mapped_column(String(20))

    sessoes: Mapped[list["SessaoLogin"]] = relationship(back_populates="usuario", cascade="all, delete-orphan")
    conversas: Mapped[list["Conversa"]] = relationship(back_populates="usuario", cascade="all, delete-orphan")
    memorias: Mapped[list["Memoria"]] = relationship(back_populates="usuario", cascade="all, delete-orphan")
    perfil: Mapped["Perfil | None"] = relationship(back_populates="usuario", cascade="all, delete-orphan", uselist=False)
    sugestoes: Mapped[list["Sugestao"]] = relationship(back_populates="usuario", cascade="all, delete-orphan",
                                                       foreign_keys="Sugestao.usuario_id")


class SessaoLogin(Base):
    __tablename__ = "sessoes_login"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usuario: Mapped[Usuario] = relationship(back_populates="sessoes")


class Conversa(Base):
    __tablename__ = "conversas"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=novo_id)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    titulo: Mapped[str] = mapped_column(String(80), default="Nova conversa")
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    atualizada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    # estado da última resposta (perfil/carteira) para reabrir a conversa com o painel preenchido
    ultimo_estado: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    usuario: Mapped[Usuario] = relationship(back_populates="conversas")
    mensagens: Mapped[list["Mensagem"]] = relationship(back_populates="conversa", cascade="all, delete-orphan",
                                                      order_by="Mensagem.id")


class Mensagem(Base):
    __tablename__ = "mensagens"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversa_id: Mapped[str] = mapped_column(ForeignKey("conversas.id", ondelete="CASCADE"), index=True)
    papel: Mapped[str] = mapped_column(String(10))  # user | assistant
    conteudo: Mapped[str] = mapped_column(Text)
    citacoes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    conversa: Mapped[Conversa] = relationship(back_populates="mensagens")


class Perfil(Base):
    __tablename__ = "perfis"
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True)
    respostas: Mapped[dict] = mapped_column(JSON, default=dict)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    usuario: Mapped[Usuario] = relationship(back_populates="perfil")


class Memoria(Base):
    __tablename__ = "memorias"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    texto: Mapped[str] = mapped_column(String(300))
    conversa_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    usuario: Mapped[Usuario] = relationship(back_populates="memorias")


class Sugestao(Base):
    __tablename__ = "sugestoes"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    usuario_id: Mapped[str | None] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=True, index=True)
    texto: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="pendente", index=True)  # pendente | aprovada | rejeitada
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    revisor: Mapped[str | None] = mapped_column(String(30), nullable=True)
    revisada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    nota: Mapped[str | None] = mapped_column(Text, nullable=True)
    usuario: Mapped[Usuario | None] = relationship(back_populates="sugestoes", foreign_keys=[usuario_id])


def criar_motor(url: str | None = None):
    url = url or config.DATABASE_URL
    kwargs = {"pool_pre_ping": True}  # o Neon "dorme" quando ocioso; testa a conexão antes de usar
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs.update(pool_size=5, max_overflow=5, pool_recycle=300)
    motor = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        @event.listens_for(motor, "connect")
        def _fk(conexao, _):  # SQLite só respeita ON DELETE CASCADE com isto ligado
            conexao.execute("PRAGMA foreign_keys=ON")
    return motor


motor = criar_motor()
SessaoBanco = sessionmaker(bind=motor, expire_on_commit=False)


def configurar(url: str) -> None:
    """Troca o banco (usado pelos testes, com SQLite temporário)."""
    global motor
    motor = criar_motor(url)
    SessaoBanco.configure(bind=motor)


def criar_tabelas() -> None:
    Base.metadata.create_all(motor)


def sessao_banco():
    """Dependência FastAPI: uma sessão por requisição."""
    s = SessaoBanco()
    try:
        yield s
    finally:
        s.close()
