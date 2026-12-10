"""Integração com o SQL Server da empresa: lê os metadados e executa só o que foi liberado.

Regras (ver CLAUDE.md, "procedures e dados existentes são somente leitura"):
- só `EXEC` de procedures e `SELECT` de views, tabelas e funções liberadas em Fontes de dados;
- nomes conferidos (só letras, números e _) e sempre entre colchetes; valores sempre como
  parâmetros (`?`), nunca texto montado com o que veio da tela;
- nunca DDL (`ALTER`, `CREATE`, `DROP`) nem escrita direta nas tabelas, com uma exceção: a
  exportação de dados, só se `BPM_EXPORTACAO_GRAVAR` estiver ligada (`ExportadorSql`).
"""

import json
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.catalogo.fontes import ObjetoCatalogo
from app.exportacao.comandos import Comando

log = logging.getLogger(__name__)

Linha = dict[str, Any]
LIMITE_LINHAS = 500
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
_PARAM = re.compile(r"^@[A-Za-z_][A-Za-z0-9_]{0,127}$")


class ErroDaIntegracao(Exception):
    """Erro devolvido pelo outro sistema (procedure, banco ou API)."""


class NomeInvalido(ValueError):
    pass


def citar(nome: str) -> str:
    """`dbo.Nome` → `[dbo].[Nome]`, conferindo cada parte."""
    partes = nome.split(".")
    if not 1 <= len(partes) <= 2 or not all(_IDENT.match(p) for p in partes):
        raise NomeInvalido(nome)
    if len(partes) == 1:
        partes = ["dbo", partes[0]]
    return ".".join(f"[{p}]" for p in partes)


def _valor(v: Any) -> Any:
    """Tabelas de itens e escolhas múltiplas vão como JSON (a procedure lê com OPENJSON)."""
    if isinstance(v, list | dict):
        return json.dumps(v, ensure_ascii=False, default=str)
    return v


def _limpar(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime | date):
        return v.isoformat()
    if isinstance(v, bytes):
        return None
    return v


@dataclass(frozen=True)
class Descoberto:
    """Um objeto do banco, como o catálogo do SQL Server o descreve."""

    nome: str  # schema.nome
    objeto: str  # proc, view, tabela ou funcao
    parametros: tuple[str, ...]
    colunas: tuple[str, ...]
    escalar: bool = False


_TIPOS = {"P": "proc", "V": "view", "U": "tabela", "IF": "funcao", "TF": "funcao", "FN": "funcao"}

_SQL_OBJETOS = """
SELECT o.object_id, s.name AS esquema, o.name AS nome, o.type AS tipo
FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id
WHERE o.type IN ('P','V','U','IF','TF','FN') AND o.is_ms_shipped = 0
ORDER BY s.name, o.name
"""
_SQL_PARAMETROS = """
SELECT p.object_id, p.name FROM sys.parameters p
WHERE p.name <> '' ORDER BY p.object_id, p.parameter_id
"""
_SQL_COLUNAS = "SELECT c.object_id, c.name FROM sys.columns c ORDER BY c.object_id, c.column_id"
_SQL_RESULTADO_PROC = (
    "SELECT name FROM sys.dm_exec_describe_first_result_set_for_object(?, 0) "
    "WHERE name IS NOT NULL ORDER BY column_ordinal"
)


class ExecutorSql:
    def __init__(self, conexao: str, tempo_limite: int, conectar: Callable[..., Any] | None = None):
        self._conexao = conexao
        self._tempo = tempo_limite
        self._conectar = conectar  # os testes passam uma conexão falsa

    def _abrir(self, autocommit: bool = True) -> Any:
        if self._conectar is not None:
            return self._conectar()
        import pyodbc  # só quando a integração está configurada

        con = pyodbc.connect(self._conexao, autocommit=autocommit, timeout=self._tempo)
        con.timeout = self._tempo
        return con

    # ---------- metadados (só leitura) ----------

    def descobrir(self) -> list[Descoberto]:
        with self._abrir() as con:
            cur = con.cursor()
            objetos = cur.execute(_SQL_OBJETOS).fetchall()
            params: dict[int, list[str]] = {}
            for oid, nome in cur.execute(_SQL_PARAMETROS).fetchall():
                params.setdefault(oid, []).append(nome)
            colunas: dict[int, list[str]] = {}
            for oid, nome in cur.execute(_SQL_COLUNAS).fetchall():
                colunas.setdefault(oid, []).append(nome)
            achados = []
            for oid, esquema, nome, tipo in objetos:
                tipo = tipo.strip()
                cols = colunas.get(oid, [])
                if tipo == "P":
                    try:
                        cols = [r[0] for r in cur.execute(_SQL_RESULTADO_PROC, oid).fetchall()]
                    except Exception:  # procedure com tabela temporária: colunas na 1ª execução
                        cols = []
                achados.append(
                    Descoberto(
                        nome=f"{esquema}.{nome}",
                        objeto=_TIPOS[tipo],
                        parametros=tuple(params.get(oid, [])),
                        colunas=("valor",) if tipo == "FN" else tuple(cols),
                        escalar=tipo == "FN",
                    )
                )
            return achados

    # ---------- execução ----------

    def executar(self, obj: ObjetoCatalogo, parametros: Mapping[str, Any]) -> list[Linha]:
        """Procedure: `EXEC [s].[n] @p = ?` com os parâmetros que ela tem."""
        nomes = [p for p in parametros if p in obj.parametros]
        for p in nomes:
            if not _PARAM.match(p):
                raise NomeInvalido(p)
        texto = f"SET NOCOUNT ON; EXEC {citar(obj.nome)} " + ", ".join(f"{p} = ?" for p in nomes)
        return self._consultar(texto, [_valor(parametros[p]) for p in nomes])

    def selecionar(
        self, obj: ObjetoCatalogo, filtros: Sequence[tuple[str, str, Any]]
    ) -> list[Linha]:
        """View ou tabela: `SELECT TOP (500) * ... WHERE [coluna] = ?` (colunas conferidas)."""
        condicoes, valores = [], []
        for coluna, op, valor in filtros:
            if coluna not in obj.colunas or not _IDENT.match(coluna):
                raise NomeInvalido(coluna)
            if op == "contem":
                condicoes.append(f"[{coluna}] LIKE ?")
                valores.append(f"%{valor}%")
            else:
                condicoes.append(f"[{coluna}] {'=' if op == '=' else '<>'} ?")
                valores.append(valor)
        onde = f" WHERE {' AND '.join(condicoes)}" if condicoes else ""
        return self._consultar(
            f"SELECT TOP ({LIMITE_LINHAS}) * FROM {citar(obj.nome)}{onde}", valores
        )

    def funcao(self, obj: ObjetoCatalogo, parametros: Mapping[str, Any]) -> list[Linha]:
        """Função: os parâmetros na ordem em que ela os declara."""
        valores = [_valor(parametros.get(p)) for p in obj.parametros]
        marcas = ", ".join("?" for _ in valores)
        if obj.escalar:
            texto = f"SELECT {citar(obj.nome)}({marcas}) AS [valor]"
        else:
            texto = f"SELECT TOP ({LIMITE_LINHAS}) * FROM {citar(obj.nome)}({marcas})"
        return self._consultar(texto, valores)

    def _consultar(self, texto: str, valores: list[Any]) -> list[Linha]:
        try:
            with self._abrir() as con:
                cur = con.cursor()
                cur.execute(texto, *valores)
                while cur.description is None:  # pula as mensagens sem linhas
                    if not cur.nextset():
                        return []
                nomes = [d[0] for d in cur.description]
                return [
                    {n: _limpar(v) for n, v in zip(nomes, linha, strict=False)}
                    for linha in cur.fetchmany(LIMITE_LINHAS)
                ]
        except NomeInvalido:
            raise
        except Exception as erro:  # erro do banco ou RAISERROR/THROW da procedure
            raise ErroDaIntegracao(str(erro)) from erro


class ExportadorSql:
    """Exportar dados: grava os comandos de um pedido numa transação só (todos ou nenhum)."""

    def __init__(self, executor: ExecutorSql) -> None:
        self._executor = executor

    def exportar(self, protocolo: str, comandos: Sequence[Comando]) -> None:
        if not comandos:
            return
        try:
            with self._executor._abrir(autocommit=False) as con:
                cur = con.cursor()
                for c in comandos:
                    cur.execute(c.sql(), *c.parametros())
                con.commit()
        except Exception:  # a exportação nunca derruba o pedido; fica no log para a TI
            log.exception("exportação do pedido %s falhou", protocolo)
