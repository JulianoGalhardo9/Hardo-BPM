"""Catálogo: o único caminho dos processos até os dados e sistemas da empresa.

Junta três origens, com a mesma interface:
- os exemplos simulados (só quando os exemplos estão ligados; nada sai da máquina);
- os objetos do SQL Server liberados em Fontes de dados (`sql.py`);
- as chamadas HTTP cadastradas em Fontes de dados (`http.py`).

Um objeto de Fontes de dados com o mesmo nome de um exemplo vale no lugar dele.
"""

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from app.catalogo.fontes import FontesDados, ObjetoCatalogo
from app.catalogo.http import ExecutorHttp
from app.catalogo.simulado import (
    PROCEDURES,
    TIPOS_DO_FORMULARIO,
    CatalogoSimulado,
    ProcedureNaoLiberada,
    ProcedureSimulada,
)
from app.catalogo.sql import ExecutorSql
from app.config import Settings

Linha = dict[str, Any]


class ItemCatalogo(Protocol):
    @property
    def nome(self) -> str: ...
    @property
    def tipo(self) -> str: ...
    @property
    def descricao(self) -> str: ...
    @property
    def parametros(self) -> tuple[str, ...]: ...
    @property
    def colunas(self) -> tuple[str, ...]: ...
    @property
    def objeto(self) -> str: ...


class LeitorCatalogo(Protocol):
    """O que o resto do sistema usa do catálogo (o simulado e o real têm as mesmas operações)."""

    def procedures(self) -> Sequence[ItemCatalogo]: ...
    def executar(self, nome: str, parametros: Mapping[str, Any]) -> list[Linha]: ...
    def ler(
        self,
        nome: str,
        objeto: str,
        parametros: Mapping[str, Any],
        filtros: Sequence[tuple[str, str, Any]] = (),
    ) -> list[Linha]: ...
    def listar(self, nome: str, parametros: Mapping[str, Any]) -> list[Linha]: ...
    def consultar(self, nome: str, parametros: Mapping[str, Any]) -> Linha | None: ...


class Catalogo:
    def __init__(
        self,
        settings: Settings,
        com_exemplos: bool = True,
        sql: ExecutorSql | None = None,
        http: ExecutorHttp | None = None,
    ) -> None:
        self.fontes = FontesDados()
        self._simulado = CatalogoSimulado()
        self._exemplos: dict[str, ProcedureSimulada] = dict(PROCEDURES) if com_exemplos else {}
        conexao = settings.integracao_sql
        self.sql = sql or (
            ExecutorSql(conexao.get_secret_value(), settings.integracao_tempo_limite)
            if conexao
            else None
        )
        self.http = http or ExecutorHttp(settings.integracao_tempo_limite)

    # ---------- o que existe ----------

    def procedures(self) -> list[ItemCatalogo]:
        reais = self.fontes.habilitados()
        itens: list[ItemCatalogo] = [p for n, p in self._exemplos.items() if n not in reais]
        itens += list(reais.values())
        return sorted(itens, key=lambda p: p.nome)

    def _real(self, nome: str) -> ObjetoCatalogo | None:
        return self.fontes.habilitados().get(nome)

    def _item(self, nome: str) -> ItemCatalogo:
        obj = self._real(nome)
        if obj is not None:
            return obj
        if nome in self._exemplos:
            return self._exemplos[nome]
        raise ProcedureNaoLiberada(nome)

    # ---------- execução ----------

    def executar(self, nome: str, parametros: Mapping[str, Any]) -> list[Linha]:
        obj = self._real(nome)
        if obj is None:
            if nome not in self._exemplos:
                raise ProcedureNaoLiberada(nome)
            return self._simulado.executar(nome, parametros)
        # a chave de execução só vai se a procedure/API a recebe (HTTP também a ganha no
        # cabeçalho Idempotency-Key)
        permitidos = set(obj.parametros) | {"@chave_execucao"}
        desconhecidos = set(parametros) - permitidos
        if desconhecidos:
            raise ProcedureNaoLiberada(f"{nome}: parâmetros desconhecidos {sorted(desconhecidos)}")
        if obj.origem == "http":
            return self.http.chamar(obj, parametros)
        if self.sql is None:
            raise ProcedureNaoLiberada(f"{nome}: a integração com o SQL Server não está ligada")
        if obj.objeto == "funcao":
            return self.sql.funcao(obj, parametros)
        if obj.objeto in ("view", "tabela"):
            return self.sql.selecionar(obj, ())
        return self.sql.executar(obj, parametros)

    def ler(
        self,
        nome: str,
        objeto: str,
        parametros: Mapping[str, Any],
        filtros: Sequence[tuple[str, str, Any]] = (),
    ) -> list[Linha]:
        """Leitura do formulário: só objetos de lista ou consulta, do tipo pedido."""
        obj = self._real(nome)
        if obj is None:
            if nome not in self._exemplos:
                raise ProcedureNaoLiberada(nome)
            return self._simulado.ler(nome, objeto, parametros, filtros)
        if obj.tipo not in TIPOS_DO_FORMULARIO or obj.objeto != objeto:
            raise ProcedureNaoLiberada(nome)
        if objeto in ("view", "tabela"):
            for coluna, _op, _v in filtros:
                if coluna not in obj.colunas:
                    raise ProcedureNaoLiberada(f"{nome}: coluna desconhecida {coluna}")
            if self.sql is None:
                raise ProcedureNaoLiberada(f"{nome}: a integração com o SQL Server não está ligada")
            return self.sql.selecionar(obj, filtros)
        return self.executar(nome, parametros)

    def listar(self, nome: str, parametros: Mapping[str, Any]) -> list[Linha]:
        if self._item(nome).tipo != "lista":
            raise ProcedureNaoLiberada(nome)
        return self.executar(nome, parametros)

    def consultar(self, nome: str, parametros: Mapping[str, Any]) -> Linha | None:
        """Consulta (botão do formulário): a primeira linha devolvida, ou nada."""
        if self._item(nome).tipo != "consulta":
            raise ProcedureNaoLiberada(nome)
        linhas = self.executar(nome, parametros)
        return linhas[0] if linhas else None

    def listar_lojas(self) -> list[Linha]:
        """Lojas para as subfunções: a lista de exemplo, se houver; senão, só as do sistema."""
        try:
            return self.listar("CAD_LISTA_LOJAS", {})
        except ProcedureNaoLiberada:
            return []
