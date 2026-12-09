"""Tabelas do schema bpm.

Cada fase acrescenta as suas tabelas aqui e numa migração Alembic nova.
Fase 1: usuários e grupos, sincronizados do Okta a cada login.
"""

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Unicode, func
from sqlalchemy.dialects.mssql import DATETIME2
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infra.db import Base


class Usuario(Base):
    __tablename__ = "Usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(Unicode(200), unique=True)
    nome: Mapped[str] = mapped_column(Unicode(200))
    email: Mapped[str | None] = mapped_column(Unicode(320))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    criado_em: Mapped[datetime] = mapped_column(DATETIME2, server_default=func.sysutcdatetime())
    ultimo_login_em: Mapped[datetime | None] = mapped_column(DATETIME2)

    grupos: Mapped[list["Grupo"]] = relationship(secondary="bpm.UsuarioGrupo")


class Grupo(Base):
    __tablename__ = "Grupo"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(Unicode(256), unique=True)
    criado_em: Mapped[datetime] = mapped_column(DATETIME2, server_default=func.sysutcdatetime())


class UsuarioGrupo(Base):
    __tablename__ = "UsuarioGrupo"

    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("bpm.Usuario.id", ondelete="CASCADE"), primary_key=True
    )
    grupo_id: Mapped[int] = mapped_column(
        ForeignKey("bpm.Grupo.id", ondelete="CASCADE"), primary_key=True, index=True
    )
