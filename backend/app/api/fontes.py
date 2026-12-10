"""Administração › Fontes de dados: o que os processos podem ler e executar.

- SQL Server: a tela lista os objetos do banco da empresa (só leitura dos metadados) e o admin
  libera os que os processos podem usar; parâmetros e colunas vêm sempre do banco.
- HTTP: o admin cadastra a chamada (URL, método, cabeçalhos, parâmetros e colunas).
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import UsuarioLogado, usuario_dev
from app.api.processos import CatalogoDep, RepoDep
from app.catalogo.fontes import (
    MASCARA,
    NOME_HTTP,
    ObjetoCatalogo,
    RegraFonteViolada,
)
from app.catalogo.simulado import ProcedureNaoLiberada
from app.catalogo.sql import Descoberto, ErroDaIntegracao, NomeInvalido, citar
from app.construtor.pacote import objetos_usados

router = APIRouter(prefix="/api/admin/fontes", tags=["fontes de dados"])
DevDep = Annotated[UsuarioLogado, Depends(usuario_dev)]
TipoUso = Literal["lista", "consulta", "acao", "responsavel"]


class FonteSaida(BaseModel):
    nome: str
    origem: str  # sql, http ou exemplo
    tipo: str
    objeto: str
    descricao: str
    parametros: list[str]
    colunas: list[str]
    habilitado: bool
    em_uso: list[str] = []  # códigos dos processos que usam
    metodo: str = ""
    url: str = ""
    cabecalhos: dict[str, str] = {}  # valores sempre mascarados
    caminho_resposta: str = ""
    atualizado_por: str | None = None


class Fontes(BaseModel):
    sql_configurado: bool
    objetos: list[FonteSaida]


class DescobertoSaida(BaseModel):
    nome: str
    objeto: str
    parametros: list[str]
    colunas: list[str]
    liberado: bool


class LiberarSql(BaseModel):
    nome: str = Field(min_length=1, max_length=260)
    tipo: TipoUso
    descricao: str = Field("", max_length=300)


class FonteHttp(BaseModel):
    nome: str = Field(min_length=2, max_length=80)
    tipo: TipoUso
    descricao: str = Field("", max_length=300)
    metodo: Literal["GET", "POST", "PUT"] = "POST"
    url: str = Field(min_length=8, max_length=2000, pattern=r"^https?://")
    cabecalhos: dict[str, str] = {}
    parametros: list[str] = []
    colunas: list[str] = []
    caminho_resposta: str = Field("", max_length=200)


class MudancaFonte(BaseModel):
    habilitado: bool | None = None
    tipo: TipoUso | None = None
    descricao: str | None = Field(None, max_length=300)


class Teste(BaseModel):
    parametros: dict[str, Any] = {}


class ResultadoTeste(BaseModel):
    linhas: list[dict[str, Any]]
    total: int


def _usos(repo: RepoDep) -> dict[str, list[str]]:
    usos: dict[str, list[str]] = {}
    for p in repo.listar() + [r for r in (repo.rascunho(x.codigo) for x in repo.listar()) if r]:
        for nome in objetos_usados(p):
            if p.codigo not in usos.setdefault(nome, []):
                usos[nome].append(p.codigo)
    return usos


def _saida(o: Any, origem: str, usos: dict[str, list[str]]) -> FonteSaida:
    return FonteSaida(
        nome=o.nome,
        origem=origem,
        tipo=o.tipo,
        objeto=o.objeto,
        descricao=o.descricao,
        parametros=[p for p in o.parametros if p != "@chave_execucao"],
        colunas=list(o.colunas),
        habilitado=getattr(o, "habilitado", True),
        em_uso=sorted(usos.get(o.nome, [])),
        metodo=getattr(o, "metodo", "") if origem == "http" else "",
        url=getattr(o, "url", "") if origem == "http" else "",
        cabecalhos={k: MASCARA for k in getattr(o, "cabecalhos", {})},
        caminho_resposta=getattr(o, "caminho_resposta", ""),
        atualizado_por=getattr(o, "atualizado_por", None),
    )


@router.get("")
def listar(_eu: DevDep, catalogo: CatalogoDep, repo: RepoDep) -> Fontes:
    usos = _usos(repo)
    reais = {o.nome for o in catalogo.fontes.listar()}
    objetos = [_saida(o, o.origem, usos) for o in catalogo.fontes.listar()]
    objetos += [
        _saida(p, "exemplo", usos) for n, p in sorted(catalogo._exemplos.items()) if n not in reais
    ]
    return Fontes(sql_configurado=catalogo.sql is not None, objetos=objetos)


def _descobrir(catalogo: CatalogoDep) -> list[Descoberto]:
    if catalogo.sql is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A integração com o SQL Server não está configurada (BPM_INTEGRACAO_SQL).",
        )
    try:
        return catalogo.sql.descobrir()
    except Exception as erro:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, f"Não deu para ler o banco: {erro}"
        ) from erro


@router.get("/sql/descobrir")
def descobrir(_eu: DevDep, catalogo: CatalogoDep) -> list[DescobertoSaida]:
    liberados = {o.nome for o in catalogo.fontes.listar() if o.origem == "sql"}
    return [
        DescobertoSaida(
            nome=d.nome,
            objeto=d.objeto,
            parametros=list(d.parametros),
            colunas=list(d.colunas),
            liberado=d.nome in liberados,
        )
        for d in _descobrir(catalogo)
    ]


def _do_banco(catalogo: CatalogoDep, nome: str) -> Descoberto:
    achado = next((d for d in _descobrir(catalogo) if d.nome.lower() == nome.lower()), None)
    if achado is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{nome} não existe no banco.")
    return achado


@router.post("/sql", status_code=status.HTTP_201_CREATED)
def liberar_sql(dados: LiberarSql, eu: DevDep, catalogo: CatalogoDep, repo: RepoDep) -> FonteSaida:
    """Libera um objeto do banco: parâmetros e colunas lidos do próprio banco."""
    try:
        citar(dados.nome)
    except NomeInvalido as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nome inválido.") from erro
    d = _do_banco(catalogo, dados.nome)
    if dados.tipo == "acao" and d.objeto != "proc":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Só procedures podem ser usadas como ação."
        )
    anterior = catalogo.fontes.obter(d.nome)
    obj = ObjetoCatalogo(
        nome=d.nome,
        origem="sql",
        tipo=dados.tipo,
        objeto=d.objeto,
        descricao=dados.descricao.strip(),
        parametros=d.parametros,
        colunas=d.colunas,
        escalar=d.escalar,
        habilitado=anterior.habilitado if anterior else True,
    )
    try:
        obj = catalogo.fontes.gravar(obj, eu.login)
    except RegraFonteViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    return _saida(obj, "sql", _usos(repo))


@router.post("/sql/{nome}/atualizar")
def atualizar_sql(nome: str, eu: DevDep, catalogo: CatalogoDep, repo: RepoDep) -> FonteSaida:
    """Relê os parâmetros e as colunas quando o objeto mudou no banco."""
    obj = catalogo.fontes.obter(nome)
    if obj is None or obj.origem != "sql":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fonte não encontrada")
    d = _do_banco(catalogo, nome)
    novo = ObjetoCatalogo(
        **{
            **obj.__dict__,
            "objeto": d.objeto,
            "parametros": d.parametros,
            "colunas": d.colunas,
            "escalar": d.escalar,
        }
    )
    return _saida(catalogo.fontes.gravar(novo, eu.login), "sql", _usos(repo))


def _parametro(p: str) -> str:
    p = p.strip()
    p = p if p.startswith("@") else f"@{p}"
    if not NOME_HTTP.match(p[1:]) or "." in p or "-" in p:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Parâmetro inválido: {p}")
    return p


@router.put("/http", status_code=status.HTTP_200_OK)
def gravar_http(dados: FonteHttp, eu: DevDep, catalogo: CatalogoDep, repo: RepoDep) -> FonteSaida:
    """Cadastra ou edita uma chamada HTTP (os cabeçalhos mascarados mantêm o valor guardado)."""
    nome = dados.nome.strip()
    if not NOME_HTTP.match(nome):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Use só letras, números, ponto, traço e _ no nome (começando por letra).",
        )
    colunas = [c.strip() for c in dados.colunas if c.strip()]
    anterior = catalogo.fontes.obter(nome)
    obj = ObjetoCatalogo(
        nome=nome,
        origem="http",
        tipo=dados.tipo,
        objeto="proc",
        descricao=dados.descricao.strip(),
        parametros=tuple(dict.fromkeys(_parametro(p) for p in dados.parametros if p.strip())),
        colunas=tuple(dict.fromkeys(colunas)),
        habilitado=anterior.habilitado if anterior else True,
        metodo=dados.metodo,
        url=dados.url.strip(),
        cabecalhos=dados.cabecalhos,
        caminho_resposta=dados.caminho_resposta.strip(),
    )
    try:
        obj = catalogo.fontes.gravar(obj, eu.login)
    except RegraFonteViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    return _saida(obj, "http", _usos(repo))


@router.patch("/{nome}")
def mudar(
    nome: str, dados: MudancaFonte, eu: DevDep, catalogo: CatalogoDep, repo: RepoDep
) -> FonteSaida:
    obj = catalogo.fontes.obter(nome)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fonte não encontrada")
    usos = _usos(repo)
    if dados.habilitado is False and usos.get(nome):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Em uso por {', '.join(usos[nome])}: tire dos processos antes de desligar.",
        )
    if dados.tipo == "acao" and obj.objeto != "proc":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Só procedures podem ser usadas como ação."
        )
    novo = ObjetoCatalogo(
        **{
            **obj.__dict__,
            "habilitado": obj.habilitado if dados.habilitado is None else dados.habilitado,
            "tipo": dados.tipo or obj.tipo,
            "descricao": obj.descricao if dados.descricao is None else dados.descricao.strip(),
            "cabecalhos": {k: MASCARA for k in obj.cabecalhos},  # mantém os guardados
        }
    )
    return _saida(catalogo.fontes.gravar(novo, eu.login), obj.origem, usos)


@router.delete("/{nome}", status_code=status.HTTP_204_NO_CONTENT)
def remover(nome: str, _eu: DevDep, catalogo: CatalogoDep, repo: RepoDep) -> None:
    if catalogo.fontes.obter(nome) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fonte não encontrada")
    usos = _usos(repo).get(nome)
    if usos:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Em uso por {', '.join(usos)}: tire dos processos antes."
        )
    catalogo.fontes.remover(nome)


@router.post("/{nome}/testar")
def testar(nome: str, dados: Teste, _eu: DevDep, catalogo: CatalogoDep) -> ResultadoTeste:
    """Roda a fonte com os parâmetros informados e mostra as primeiras linhas. Ações gravam
    dados no outro sistema: essas só rodam pelo fluxo (teste em homologação)."""
    item = next((p for p in catalogo.procedures() if p.nome == nome), None)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fonte não encontrada ou desligada")
    if item.tipo == "acao":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Ações gravam dados: teste pelo fluxo, com um pedido de homologação.",
        )
    params = {(k if k.startswith("@") else f"@{k}"): v for k, v in dados.parametros.items()}
    params = {k: v for k, v in params.items() if k in item.parametros}
    try:
        if item.objeto in ("view", "tabela"):
            linhas = catalogo.ler(nome, item.objeto, {}, ()) if item.tipo != "responsavel" else []
        else:
            linhas = catalogo.executar(nome, params)
    except (ErroDaIntegracao, ProcedureNaoLiberada) as erro:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(erro)) from erro
    return ResultadoTeste(linhas=linhas[:20], total=len(linhas))
