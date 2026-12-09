"""Pacote de processo: leva uma versão de um ambiente para outro (homologação → produção).

O processo é criado e testado em homologação, exportado num arquivo JSON e importado em
produção, onde entra como **rascunho**: só vai para o ar quando alguém publicar, e a
verificação ao publicar roda com o catálogo e as funções do ambiente de destino.

As funções são cadastros de cada ambiente (ids podem ser diferentes), por isso o pacote leva
o nome de cada uma e a importação as encontra pelo nome. Código puro, sem FastAPI e sem banco.
"""

import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.construtor.definicao import Processo, Responsavel
from app.formularios.esquema import Campo

FORMATO = "hardo-bpm-processo"
VERSAO_FORMATO = 1


class OrigemPacote(BaseModel):
    ambiente: str
    codigo: str
    versao: int
    exportado_em: datetime
    exportado_por: str


class Pacote(BaseModel):
    formato: str = FORMATO
    versao_formato: int = VERSAO_FORMATO
    origem: OrigemPacote
    # id da função na origem -> nome (para achar a mesma função no destino)
    funcoes: dict[str, str] = {}
    # objetos de banco que o processo usa: precisam existir (e estar liberados) no destino
    objetos: list[str] = []
    processo: dict[str, Any] = Field(default_factory=dict)


class PacoteInvalido(Exception):
    """Arquivo que não é um pacote de processo (mensagem pronta para a tela)."""


@dataclass
class Importado:
    processo: Processo
    # funções do pacote que não existem aqui (nomes)
    funcoes_faltando: list[str] = field(default_factory=list)
    # objetos de banco que não estão nas Fontes de dados daqui
    objetos_faltando: list[str] = field(default_factory=list)


def _responsaveis(p: Processo) -> Iterable[Responsavel]:
    for e in p.etapas:
        if e.responsavel:
            yield e.responsavel
    for r in p.raias:
        if r.responsavel:
            yield r.responsavel


def _campos(campos: Iterable[Campo]) -> Iterable[Campo]:
    for c in campos:
        yield c
        yield from _campos(c.colunas)


def objetos_usados(p: Processo) -> list[str]:
    """Procedures, views, tabelas e funções que o processo lê ou executa."""
    nomes: set[str] = set()
    for e in p.etapas:
        if e.procedure:
            nomes.add(e.procedure)
    for r in _responsaveis(p):
        if r.procedure:
            nomes.add(r.procedure)
    for c in _campos(p.formulario.campos()):
        if c.lista and c.lista.procedure:
            nomes.add(c.lista.procedure)
    return sorted(nomes)


def tabelas_exportacao(p: Processo) -> list[str]:
    """Tabelas de destino da aba Exportar dados (também precisam existir no destino)."""
    if not p.exportacao.habilitada:
        return []
    exp = p.exportacao
    destinos = [exp.transacao, exp.formulario, *exp.itens.values()]
    return sorted({t.tabela for t in destinos if t.tabela})


def exportar(
    p: Processo, funcoes: Mapping[str, str], ambiente: str, por: str, em: datetime
) -> Pacote:
    """Monta o pacote de uma versão. `funcoes`: id -> nome das funções deste ambiente."""
    usadas = {r.funcao for r in _responsaveis(p) if r.funcao}
    return Pacote(
        origem=OrigemPacote(
            ambiente=ambiente, codigo=p.codigo, versao=p.versao, exportado_em=em, exportado_por=por
        ),
        funcoes={f: funcoes.get(f, f) for f in sorted(usadas)},
        objetos=objetos_usados(p),
        processo=p.model_dump(by_alias=True, mode="json"),
    )


def _chave(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.casefold().split())


def ler(dados: Any) -> Pacote:
    if not isinstance(dados, dict) or dados.get("formato") != FORMATO:
        raise PacoteInvalido("Este arquivo não é um processo exportado do Hardo BPM.")
    try:
        pacote = Pacote.model_validate(dados)
    except ValueError as erro:
        raise PacoteInvalido("O arquivo do processo está incompleto ou foi alterado.") from erro
    if pacote.versao_formato > VERSAO_FORMATO:
        raise PacoteInvalido(
            "O arquivo foi exportado por uma versão mais nova do Hardo BPM. Atualize este ambiente."
        )
    return pacote


def importar(
    pacote: Pacote, funcoes: Mapping[str, str], objetos_liberados: Iterable[str]
) -> Importado:
    """Traduz as funções pelo nome e confere os objetos de banco no catálogo daqui.

    `funcoes`: id -> nome das funções deste ambiente. Função sem par fica com o id da origem:
    a verificação ao publicar acusa a função apagada, e a TI a cria em Usuários › Funções.
    """
    try:
        p = Processo.model_validate(pacote.processo)
    except ValueError as erro:
        raise PacoteInvalido("O processo do arquivo não é válido.") from erro
    por_nome = {_chave(nome): fid for fid, nome in funcoes.items()}
    traducao: dict[str, str] = {}
    faltando: list[str] = []
    for fid_origem, nome in pacote.funcoes.items():
        aqui = por_nome.get(_chave(nome))
        if aqui is None:
            faltando.append(nome)
        else:
            traducao[fid_origem] = aqui
    for r in _responsaveis(p):
        if r.funcao and r.funcao in traducao:
            r.funcao = traducao[r.funcao]
            r.descricao = funcoes[r.funcao]
    for raia in p.raias:
        if raia.responsavel and raia.responsavel.funcao in funcoes:
            raia.nome = raia.responsavel.descricao
    liberados = set(objetos_liberados)
    return Importado(
        processo=p,
        funcoes_faltando=sorted(faltando),
        objetos_faltando=[o for o in objetos_usados(p) if o not in liberados],
    )
