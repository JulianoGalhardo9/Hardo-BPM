"""Integração com os bancos de dados da empresa: PostgreSQL, MySQL/MariaDB, SQL Server, Oracle e
SQLite. Lê os metadados e executa só o que o admin liberou em Fontes de dados.

Regras (ver CLAUDE.md, "procedures e dados existentes são somente leitura"):
- só chamar procedures e funções e ler views e tabelas liberadas;
- nomes conferidos (só letras, números e _) e citados pelo próprio banco; valores sempre como
  parâmetros, nunca texto montado com o que veio da tela;
- nunca DDL nem escrita direta nas tabelas, com uma exceção: a exportação de dados (só SQL Server
  e só com `BPM_EXPORTACAO_GRAVAR`).
"""

import json
import logging
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, column, create_engine, inspect, select, table, text
from sqlalchemy.engine import URL, make_url

from app.catalogo.fontes import ObjetoCatalogo
from app.exportacao.comandos import Comando

log = logging.getLogger(__name__)

Linha = dict[str, Any]
LIMITE_LINHAS = 500
LIMITE_OBJETOS = 5000
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$#]{0,127}$")


class ErroDaIntegracao(Exception):
    """Erro devolvido pelo outro sistema (banco, procedure ou API)."""


class NomeInvalido(ValueError):
    pass


# ---------- tipos de banco ----------


@dataclass(frozen=True)
class TipoBanco:
    id: str
    nome: str
    driver: str  # drivername do SQLAlchemy
    porta: int | None
    procedures: bool  # tem procedures que devolvem linhas (EXEC/CALL)


TIPOS_BANCO: dict[str, TipoBanco] = {
    t.id: t
    for t in (
        TipoBanco("postgresql", "PostgreSQL", "postgresql+psycopg", 5432, False),
        TipoBanco("mysql", "MySQL / MariaDB", "mysql+pymysql", 3306, True),
        TipoBanco("mssql", "SQL Server", "mssql+pyodbc", 1433, True),
        TipoBanco("oracle", "Oracle", "oracle+oracledb", 1521, False),
        TipoBanco("sqlite", "SQLite (arquivo)", "sqlite", None, False),
    )
}
_SISTEMA = {
    "information_schema", "pg_catalog", "pg_toast", "sys", "mysql", "performance_schema",
    "guest", "INFORMATION_SCHEMA", "db_owner", "db_accessadmin", "db_securityadmin",
    "db_ddladmin", "db_backupoperator", "db_datareader", "db_datawriter", "db_denydatareader",
    "db_denydatawriter",
}  # fmt: skip


def montar_url(
    tipo: str,
    servidor: str,
    porta: int | None,
    banco: str,
    usuario: str,
    senha: str,
    opcoes: Mapping[str, str] | None = None,
) -> URL:
    """URL do SQLAlchemy a partir dos campos da tela (a senha nunca vai para texto montado)."""
    t = TIPOS_BANCO.get(tipo)
    if t is None:
        raise ValueError(f"Tipo de banco desconhecido: {tipo}")
    if t.id == "sqlite":
        return URL.create("sqlite", database=banco)
    query = dict(opcoes or {})
    if t.id == "mssql":
        query.setdefault("driver", "ODBC Driver 18 for SQL Server")
    if t.id == "oracle" and banco:
        query.setdefault("service_name", banco)
    return URL.create(
        t.driver,
        username=usuario or None,
        password=senha or None,
        host=servidor or None,
        port=porta or t.porta,
        database=None if t.id == "oracle" else (banco or None),
        query=query,
    )


def url_da_variavel(valor: str) -> URL:
    """BPM_INTEGRACAO_SQL: uma URL do SQLAlchemy ou (como antes) uma conexão ODBC do SQL Server."""
    if "://" in valor:
        return make_url(valor)
    return URL.create("mssql+pyodbc", query={"odbc_connect": valor})


def _ident(nome: str) -> str:
    if not _IDENT.match(nome):
        raise NomeInvalido(nome)
    return nome


def partes(nome_banco: str) -> tuple[str | None, str]:
    """`esquema.objeto` ou `objeto`, conferindo cada parte."""
    pedacos = nome_banco.split(".")
    if not 1 <= len(pedacos) <= 2:
        raise NomeInvalido(nome_banco)
    if len(pedacos) == 1:
        return None, _ident(pedacos[0])
    return _ident(pedacos[0]), _ident(pedacos[1])


def _valor(v: Any) -> Any:
    """Tabelas de itens e escolhas múltiplas vão como JSON (o banco as lê como texto JSON)."""
    if isinstance(v, list | dict):
        return json.dumps(v, ensure_ascii=False, default=str)
    return v


def _limpar(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime | date | time):
        return v.isoformat()
    if isinstance(v, UUID):
        return str(v)
    if isinstance(v, bytes | memoryview):
        return None
    return v


@dataclass(frozen=True)
class Descoberto:
    """Um objeto do banco, como o próprio banco o descreve."""

    nome: str  # esquema.nome (ou só nome)
    objeto: str  # proc, view, tabela ou funcao
    parametros: tuple[str, ...]  # sempre com @
    colunas: tuple[str, ...]
    escalar: bool = False


# ---------- executor ----------


class ExecutorBanco:
    def __init__(self, url: URL | str, tempo_limite: int, motor: Engine | None = None) -> None:
        self.url = make_url(url) if isinstance(url, str) else url
        self._tempo = tempo_limite
        self._motor = motor

    @property
    def dialeto(self) -> str:
        return self.url.get_backend_name()

    @property
    def motor(self) -> Engine:
        if self._motor is None:
            argumentos: dict[str, Any] = {}
            d = self.dialeto
            if d == "postgresql":
                argumentos = {"options": f"-c statement_timeout={self._tempo * 1000}"}
            elif d == "mysql":
                argumentos = {"read_timeout": self._tempo, "connect_timeout": 15}
            elif d == "mssql":
                argumentos = {"timeout": self._tempo}
            self._motor = create_engine(self.url, pool_pre_ping=True, connect_args=argumentos)
        return self._motor

    def fechar(self) -> None:
        if self._motor is not None:
            self._motor.dispose()
            self._motor = None

    def _citar(self, nome_banco: str) -> str:
        esquema, nome = partes(nome_banco)
        q = self.motor.dialect.identifier_preparer.quote
        return f"{q(esquema)}.{q(nome)}" if esquema else q(nome)

    # ---------- conferir e descobrir (só leitura) ----------

    def testar(self) -> None:
        sql = "SELECT 1 FROM dual" if self.dialeto == "oracle" else "SELECT 1"
        try:
            with self.motor.connect() as con:
                con.execute(text(sql))
        except Exception as erro:
            raise ErroDaIntegracao(_mensagem(erro)) from erro

    def descobrir(self) -> list[Descoberto]:
        try:
            with self.motor.connect() as con:
                achados = self._tabelas_e_views(con)
                achados += self._rotinas(con)
        except NomeInvalido:
            raise
        except Exception as erro:
            raise ErroDaIntegracao(_mensagem(erro)) from erro
        return sorted(achados, key=lambda d: (d.objeto, d.nome.lower()))[:LIMITE_OBJETOS]

    def _tabelas_e_views(self, con: Any) -> list[Descoberto]:
        insp = inspect(con)
        padrao = insp.default_schema_name
        esquemas = [s for s in insp.get_schema_names() if s not in _SISTEMA] or [padrao]
        achados: list[Descoberto] = []
        for esquema in esquemas:
            for tipo, nomes in (
                ("tabela", insp.get_table_names(schema=esquema)),
                ("view", insp.get_view_names(schema=esquema)),
            ):
                for nome in nomes:
                    if not _IDENT.match(nome) or (esquema and not _IDENT.match(esquema)):
                        continue  # nome com espaço ou acento: não dá para usar com segurança
                    cols = [c["name"] for c in insp.get_columns(nome, schema=esquema)]
                    completo = f"{esquema}.{nome}" if esquema and self.dialeto != "sqlite" else nome
                    achados.append(Descoberto(completo, tipo, (), tuple(cols)))
                    if len(achados) >= LIMITE_OBJETOS:
                        return achados
        return achados

    def _rotinas(self, con: Any) -> list[Descoberto]:
        d = self.dialeto
        if d == "mssql":
            return _rotinas_mssql(con)
        if d == "postgresql":
            return _rotinas_postgresql(con)
        if d == "mysql":
            return _rotinas_mysql(con)
        if d == "oracle":
            return _rotinas_oracle(con)
        return []  # SQLite não tem procedures nem funções guardadas

    # ---------- execução ----------

    def executar(self, obj: ObjetoCatalogo, parametros: Mapping[str, Any]) -> list[Linha]:
        """Procedure. SQL Server: `EXEC p @a = :a`; MySQL: `CALL p(:a)`; PostgreSQL e Oracle:
        `CALL p(:a)` (sem linhas de volta)."""
        alvo = self._citar(obj.nome_banco or obj.nome)
        nomes = [p for p in obj.parametros if p in parametros]
        valores = {f"p{i}": _valor(parametros[p]) for i, p in enumerate(nomes)}
        if self.dialeto == "mssql":
            for p in nomes:
                _ident(p.lstrip("@"))
            args = ", ".join(f"{p} = :p{i}" for i, p in enumerate(nomes))
            return self._rodar(f"SET NOCOUNT ON; EXEC {alvo} {args}", valores)
        # posicional, na ordem em que a procedure declara (o que faltar vai como NULL)
        valores = {f"p{i}": _valor(parametros.get(p)) for i, p in enumerate(obj.parametros)}
        args = ", ".join(f":p{i}" for i in range(len(obj.parametros)))
        return self._rodar(f"CALL {alvo}({args})", valores)

    def funcao(self, obj: ObjetoCatalogo, parametros: Mapping[str, Any]) -> list[Linha]:
        """Função: os parâmetros na ordem em que ela os declara."""
        alvo = self._citar(obj.nome_banco or obj.nome)
        valores = {f"p{i}": _valor(parametros.get(p)) for i, p in enumerate(obj.parametros)}
        args = ", ".join(f":p{i}" for i in range(len(obj.parametros)))
        if obj.escalar:
            de = " FROM dual" if self.dialeto == "oracle" else ""
            return self._rodar(f"SELECT {alvo}({args}) AS valor{de}", valores)
        if self.dialeto == "oracle":
            return self._rodar(f"SELECT * FROM TABLE({alvo}({args}))", valores)
        return self._rodar(f"SELECT * FROM {alvo}({args})", valores)

    def selecionar(
        self, obj: ObjetoCatalogo, filtros: Sequence[tuple[str, str, Any]]
    ) -> list[Linha]:
        """View ou tabela, com filtros só em colunas conhecidas (o SQLAlchemy cita os nomes e
        escreve o limite de linhas do jeito de cada banco)."""
        esquema, nome = partes(obj.nome_banco or obj.nome)
        for coluna, _op, _v in filtros:
            if coluna not in obj.colunas:
                raise NomeInvalido(coluna)
        t = table(nome, *[column(c) for c in obj.colunas], schema=esquema)
        consulta = select(*t.columns).limit(LIMITE_LINHAS)
        for coluna, op, valor in filtros:
            c = t.columns[coluna]
            if op == "contem":
                consulta = consulta.where(c.contains(str(valor), autoescape=True))
            elif op == "=":
                consulta = consulta.where(c == valor)
            else:
                consulta = consulta.where(c != valor)
        try:
            with self.motor.connect() as con:
                return _linhas(con.execute(consulta))
        except Exception as erro:
            raise ErroDaIntegracao(_mensagem(erro)) from erro

    def _rodar(self, sql: str, valores: dict[str, Any]) -> list[Linha]:
        try:
            with self.motor.begin() as con:  # a procedure grava: confirma ao fim
                resultado = con.execute(text(sql), valores)
                return _linhas(resultado) if resultado.returns_rows else []
        except NomeInvalido:
            raise
        except Exception as erro:  # erro do banco ou RAISERROR/THROW/SIGNAL da procedure
            raise ErroDaIntegracao(_mensagem(erro)) from erro


def _linhas(resultado: Any) -> list[Linha]:
    nomes = list(resultado.keys())
    return [
        {n: _limpar(v) for n, v in zip(nomes, linha, strict=False)}
        for linha in resultado.fetchmany(LIMITE_LINHAS)
    ]


def _mensagem(erro: Exception) -> str:
    """A mensagem do banco, sem a parte com o SQL e a URL que o SQLAlchemy acrescenta."""
    original = getattr(erro, "orig", None) or erro
    return str(original).split("\n[SQL:")[0].strip()[:500]


# ---------- procedures e funções de cada banco ----------


def _rotinas_mssql(con: Any) -> list[Descoberto]:
    objetos = con.execute(
        text(
            "SELECT o.object_id, s.name, o.name, o.type FROM sys.objects o "
            "JOIN sys.schemas s ON s.schema_id = o.schema_id "
            "WHERE o.type IN ('P','IF','TF','FN') AND o.is_ms_shipped = 0"
        )
    ).fetchall()
    params: dict[int, list[str]] = {}
    for oid, nome in con.execute(
        text(
            "SELECT object_id, name FROM sys.parameters WHERE name <> '' AND is_output = 0 "
            "ORDER BY object_id, parameter_id"
        )
    ):
        params.setdefault(oid, []).append(nome)
    colunas: dict[int, list[str]] = {}
    for oid, nome in con.execute(
        text("SELECT object_id, name FROM sys.columns ORDER BY object_id, column_id")
    ):
        colunas.setdefault(oid, []).append(nome)
    achados = []
    for oid, esquema, nome, tipo in objetos:
        tipo = tipo.strip()
        cols = colunas.get(oid, [])
        if tipo == "P":
            try:
                cols = [
                    r[0]
                    for r in con.execute(
                        text(
                            "SELECT name FROM sys.dm_exec_describe_first_result_set_for_object"
                            "(:o, 0) WHERE name IS NOT NULL ORDER BY column_ordinal"
                        ),
                        {"o": oid},
                    )
                ]
            except Exception:  # tabela temporária dentro: colunas só ao executar
                cols = []
        achados.append(
            Descoberto(
                f"{esquema}.{nome}",
                "proc" if tipo == "P" else "funcao",
                tuple(params.get(oid, [])),
                ("valor",) if tipo == "FN" else tuple(cols),
                escalar=tipo == "FN",
            )
        )
    return achados


def _rotinas_postgresql(con: Any) -> list[Descoberto]:
    linhas = con.execute(
        text(
            "SELECT n.nspname, p.proname, p.prokind, p.proretset, p.proargnames, "
            "p.proargmodes::text[], p.pronargs "
            "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname NOT IN ('pg_catalog', 'information_schema') "
            "AND n.nspname NOT LIKE 'pg_%' AND p.prokind IN ('f', 'p')"
        )
    ).fetchall()
    achados = []
    for esquema, nome, tipo, conjunto, nomes, modos, n_entrada in linhas:
        nomes = list(nomes or [])
        modos = list(modos or ["i"] * len(nomes))
        entrada = [f"@{x}" for x, m in zip(nomes, modos, strict=False) if m in ("i", "b") and x]
        saida = [x for x, m in zip(nomes, modos, strict=False) if m in ("o", "t", "b") and x]
        if len(entrada) < n_entrada:  # parâmetro sem nome: não dá para ligar a um campo
            continue
        escalar = tipo == "f" and not conjunto and not saida
        achados.append(
            Descoberto(
                f"{esquema}.{nome}",
                "proc" if tipo == "p" else "funcao",
                tuple(entrada),
                ("valor",) if escalar else tuple(saida),
                escalar=escalar,
            )
        )
    return achados


def _rotinas_mysql(con: Any) -> list[Descoberto]:
    rotinas = con.execute(
        text(
            "SELECT ROUTINE_SCHEMA, ROUTINE_NAME, ROUTINE_TYPE FROM information_schema.ROUTINES "
            "WHERE ROUTINE_SCHEMA = DATABASE()"
        )
    ).fetchall()
    params: dict[str, list[str]] = {}
    for nome, param in con.execute(
        text(
            "SELECT SPECIFIC_NAME, PARAMETER_NAME FROM information_schema.PARAMETERS "
            "WHERE SPECIFIC_SCHEMA = DATABASE() AND PARAMETER_MODE IN ('IN', 'INOUT') "
            "ORDER BY SPECIFIC_NAME, ORDINAL_POSITION"
        )
    ):
        params.setdefault(nome, []).append(f"@{param}")
    return [
        Descoberto(
            f"{esquema}.{nome}",
            "proc" if tipo == "PROCEDURE" else "funcao",
            tuple(params.get(nome, [])),
            () if tipo == "PROCEDURE" else ("valor",),
            escalar=tipo != "PROCEDURE",
        )
        for esquema, nome, tipo in rotinas
    ]


def _rotinas_oracle(con: Any) -> list[Descoberto]:
    rotinas = con.execute(
        text(
            "SELECT object_name, object_type FROM user_objects "
            "WHERE object_type IN ('PROCEDURE', 'FUNCTION') AND status = 'VALID'"
        )
    ).fetchall()
    params: dict[str, list[str]] = {}
    for nome, param in con.execute(
        text(
            "SELECT object_name, argument_name FROM user_arguments "
            "WHERE package_name IS NULL AND position > 0 AND in_out IN ('IN', 'IN/OUT') "
            "ORDER BY object_name, position"
        )
    ):
        params.setdefault(nome, []).append(f"@{param}")
    return [
        Descoberto(
            nome,
            "proc" if tipo == "PROCEDURE" else "funcao",
            tuple(params.get(nome, [])),
            () if tipo == "PROCEDURE" else ("valor",),
            escalar=tipo == "FUNCTION",
        )
        for nome, tipo in rotinas
    ]


# ---------- exportação ----------


class ExportadorSql:
    """Exportar dados (só SQL Server): grava os comandos de um pedido numa transação só."""

    def __init__(self, executor: ExecutorBanco) -> None:
        self._executor = executor

    def exportar(self, protocolo: str, comandos: Sequence[Comando]) -> None:
        if not comandos:
            return
        try:
            with self._executor.motor.begin() as con:
                for c in comandos:
                    con.exec_driver_sql(c.sql(), tuple(c.parametros()))
        except Exception:  # a exportação nunca derruba o pedido; fica no log para a TI
            log.exception("exportação do pedido %s falhou", protocolo)
