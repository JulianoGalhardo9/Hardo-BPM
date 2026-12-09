"""Exportar dados da transação: monta os comandos que gravam o pedido nas tabelas configuradas.

Python puro, sem banco. Para cada pedido gera comandos SQL **parametrizados** (os valores
nunca entram no texto do SQL), só para tabelas e colunas de nome válido, configuradas na aba
"Exportar dados" do construtor. Quem executa é um `Exportador` injetado:

- protótipo: `ExportadorSimulado`, que não grava nada (só guarda o que gravaria);
- produção (MVP): um executor pyodbc no banco configurado, que só grava quando a variável
  `BPM_EXPORTACAO_GRAVAR` estiver ligada. Ver a regra no CLAUDE.md.
"""

import logging
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol

from app.construtor.definicao import Processo, TabelaExportacao
from app.formularios.esquema import Campo, TipoCampo

log = logging.getLogger(__name__)

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")

# dados do sistema que podem ir para uma coluna (além dos campos do formulário)
DADOS_TRANSACAO = {
    "$protocolo": "Protocolo",
    "$processo": "Código do processo",
    "$criado_em": "Data de criação",
    "$status": "Status",
}
LINHA = "$linha"  # nº da linha, nas tabelas de itens


def coluna_valida(nome: str) -> bool:
    return bool(_IDENT.match(nome))


def tabela_valida(nome: str) -> bool:
    """`Tabela` ou `schema.Tabela`, só letras, números e _."""
    partes = nome.split(".")
    return 1 <= len(partes) <= 2 and all(_IDENT.match(p) for p in partes)


def _citar(nome: str) -> str:
    return ".".join(f"[{p}]" for p in nome.split("."))


@dataclass(frozen=True)
class Coluna:
    nome: str  # coluna no banco
    origem: str  # id do campo ou dado do sistema ($protocolo...)
    valor: Any
    chave: bool = False  # identifica a linha ($protocolo e, nos itens, $linha)


@dataclass(frozen=True)
class Comando:
    tabela: str
    acao: Literal["insert_update", "insert"]
    colunas: tuple[Coluna, ...]

    def _texto(self, marcador: Any) -> str:
        chaves = [c for c in self.colunas if c.chave]
        todas = ", ".join(_citar(c.nome) for c in self.colunas)
        valores = ", ".join(marcador(c) for c in self.colunas)
        insert = f"INSERT INTO {_citar(self.tabela)} ({todas}) VALUES ({valores});"
        if self.acao == "insert":
            return insert
        outras = [c for c in self.colunas if not c.chave]
        onde = " AND ".join(f"{_citar(c.nome)} = {marcador(c)}" for c in chaves)
        if not outras:  # só chaves: insere se ainda não existe
            return f"IF NOT EXISTS (SELECT 1 FROM {_citar(self.tabela)} WHERE {onde})\n  {insert}"
        sets = ", ".join(f"{_citar(c.nome)} = {marcador(c)}" for c in outras)
        return (
            f"UPDATE {_citar(self.tabela)} SET {sets} WHERE {onde};\nIF @@ROWCOUNT = 0\n  {insert}"
        )

    def sql(self) -> str:
        """Texto para o pyodbc: cada valor é um `?`."""
        return self._texto(lambda _c: "?")

    def parametros(self) -> list[Any]:
        chaves = [c for c in self.colunas if c.chave]
        outras = [c for c in self.colunas if not c.chave]
        insert = [c.valor for c in self.colunas]
        if self.acao == "insert":
            return insert
        if not outras:
            return [c.valor for c in chaves] + insert
        return [c.valor for c in outras] + [c.valor for c in chaves] + insert

    def sql_legivel(self) -> str:
        """Para a tela: no lugar de cada `?`, de onde vem o valor (@campo, @$protocolo)."""
        return self._texto(lambda c: f"@{c.origem.lstrip('$')}")


@dataclass(frozen=True)
class DadosPedido:
    protocolo: str
    processo: str
    criado_em: datetime | None
    status: str
    dados: Mapping[str, Any]


def _texto_do_valor(valor: Any) -> Any:
    """Listas viram texto: anexos pelo nome do arquivo, escolhas separadas por vírgula."""
    if isinstance(valor, list):
        return ", ".join(str(v.get("nome", "")) if isinstance(v, dict) else str(v) for v in valor)
    if isinstance(valor, dict):
        return None
    return valor


def _sistema(origem: str, pedido: DadosPedido) -> Any:
    return {
        "$protocolo": pedido.protocolo,
        "$processo": pedido.processo,
        "$criado_em": pedido.criado_em,
        "$status": pedido.status,
    }.get(origem)


def _colunas(destino: TabelaExportacao, valor_de: Any, chaves: set[str]) -> tuple[Coluna, ...]:
    return tuple(
        Coluna(nome=col, origem=origem, valor=valor_de(origem), chave=origem in chaves)
        for origem, col in destino.colunas.items()
        if col.strip()
    )


def _pronta(destino: TabelaExportacao, chaves: set[str]) -> bool:
    usadas = {o for o, c in destino.colunas.items() if c.strip()}
    return bool(destino.tabela.strip()) and chaves <= usadas


def montar(processo: Processo, pedido: DadosPedido) -> list[Comando]:
    """Comandos para gravar o pedido como está agora. Vazio se a exportação estiver desligada."""
    exp = processo.exportacao
    if not exp.habilitada:
        return []
    acao: Literal["insert_update", "insert"] = (
        "insert_update" if exp.estrategia == "insert_update" else "insert"
    )
    comandos: list[Comando] = []
    chave = {"$protocolo"}

    def do_pedido(origem: str) -> Any:
        if origem.startswith("$"):
            return _sistema(origem, pedido)
        return _texto_do_valor(pedido.dados.get(origem))

    for destino in (exp.transacao, exp.formulario):
        if _pronta(destino, chave):
            comandos.append(Comando(destino.tabela, acao, _colunas(destino, do_pedido, chave)))

    chave_itens = {"$protocolo", LINHA}
    for campo_id, destino in exp.itens.items():
        linhas = pedido.dados.get(campo_id)
        if not _pronta(destino, chave_itens) or not isinstance(linhas, list):
            continue
        for n, linha in enumerate(linhas, start=1):
            if not isinstance(linha, dict):
                continue

            def da_linha(origem: str, linha: dict[str, Any] = linha, n: int = n) -> Any:
                if origem == LINHA:
                    return n
                if origem.startswith("$"):
                    return _sistema(origem, pedido)
                return _texto_do_valor(linha.get(origem))

            comandos.append(Comando(destino.tabela, acao, _colunas(destino, da_linha, chave_itens)))
    return comandos


# ---------- verificação ao publicar ----------


def _campos_exportaveis(processo: Processo) -> dict[str, Campo]:
    sem_dado = (TipoCampo.INFORMATIVO, TipoCampo.CONSULTA, TipoCampo.TABELA)
    return {c.id: c for c in processo.formulario.campos() if c.tipo not in sem_dado}


def verificar(processo: Processo) -> list[tuple[str | None, str]]:
    """Problemas da configuração: (id do campo ou None, mensagem)."""
    exp = processo.exportacao
    if not exp.habilitada:
        return []
    problemas: list[tuple[str | None, str]] = []
    campos = _campos_exportaveis(processo)
    tabelas = {c.id: c for c in processo.formulario.campos() if c.tipo == TipoCampo.TABELA}

    def conferir(nome: str, destino: TabelaExportacao, validas: set[str], chaves: set[str]) -> None:
        if not destino.tabela.strip():
            problemas.append((None, f"Exportação: falta o nome da tabela de {nome}."))
            return
        if not tabela_valida(destino.tabela.strip()):
            problemas.append(
                (None, f"Exportação: “{destino.tabela}” não é um nome de tabela válido.")
            )
        usadas: dict[str, str] = {}
        for origem, col in destino.colunas.items():
            col = col.strip()
            if not col:
                continue
            if origem not in validas:
                problemas.append((None, f"Exportação ({nome}): o dado “{origem}” não existe."))
            if not coluna_valida(col):
                problemas.append(
                    (origem, f"Exportação ({nome}): “{col}” não é um nome de coluna válido.")
                )
            elif col.lower() in usadas:
                problemas.append((origem, f"Exportação ({nome}): a coluna “{col}” está repetida."))
            usadas[col.lower()] = origem
        for ch in chaves:
            if not destino.colunas.get(ch, "").strip():
                rotulo = "Protocolo" if ch == "$protocolo" else "Nº da linha"
                problemas.append((None, f"Exportação ({nome}): diga a coluna do {rotulo}."))

    conferir("transação", exp.transacao, set(DADOS_TRANSACAO), {"$protocolo"})
    conferir("formulário", exp.formulario, set(DADOS_TRANSACAO) | set(campos), {"$protocolo"})
    for campo_id, destino in exp.itens.items():
        tabela = tabelas.get(campo_id)
        if tabela is None:
            problemas.append((None, f"Exportação: a tabela de itens “{campo_id}” não existe."))
            continue
        if not destino.tabela.strip() and not any(c.strip() for c in destino.colunas.values()):
            continue  # tabela de itens que não é exportada
        validas = {"$protocolo", LINHA} | {c.id for c in tabela.colunas}
        conferir(f"“{tabela.rotulo}”", destino, validas, {"$protocolo", LINHA})
    return problemas


# ---------- quem executa ----------


class Exportador(Protocol):
    def exportar(self, protocolo: str, comandos: Sequence[Comando]) -> None: ...


class ExportadorSimulado:
    """Protótipo: não grava nada. Guarda o último lote de cada pedido, para conferência."""

    def __init__(self) -> None:
        self.lotes: dict[str, list[Comando]] = {}

    def exportar(self, protocolo: str, comandos: Sequence[Comando]) -> None:
        if not comandos:
            return
        self.lotes[protocolo] = list(comandos)
        tabelas = sorted({c.tabela for c in comandos})
        log.info(
            "exportação simulada (nada gravado): %d comando(s) em %s",
            len(comandos),
            ", ".join(tabelas),
        )
