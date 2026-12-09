"""Acesso ao schema bpm via SQLAlchemy."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

SCHEMA = "bpm"

# Nomes estáveis para índices e constraints, para as migrações não variarem por banco.
_CONVENCAO_NOMES = {
    "ix": "IX_%(table_name)s_%(column_0_N_name)s",
    "uq": "UQ_%(table_name)s_%(column_0_N_name)s",
    "ck": "CK_%(table_name)s_%(constraint_name)s",
    "fk": "FK_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "PK_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA, naming_convention=_CONVENCAO_NOMES)


class BancoNaoConfigurado(RuntimeError):
    pass


@lru_cache
def get_engine() -> Engine:
    url = get_settings().database_url
    if url is None:
        raise BancoNaoConfigurado("Defina BPM_DATABASE_URL no .env")
    return create_engine(url.get_secret_value(), pool_pre_ping=True, fast_executemany=True)


def get_session() -> Iterator[Session]:
    fabrica = sessionmaker(bind=get_engine(), expire_on_commit=False)
    with fabrica() as sessao:
        yield sessao
