"""Administração › Fontes de dados: o que os processos podem ler e executar.

- Bancos de dados: o admin cadastra as conexões (PostgreSQL, MySQL/MariaDB, SQL Server, Oracle,
  SQLite); a tela lista os objetos do banco (só leitura dos metadados) e o admin libera os que os
  processos podem usar. Parâmetros e colunas vêm sempre do banco.
- HTTP: o admin cadastra a chamada (URL, método, cabeçalhos, parâmetros e colunas).
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import UsuarioLogado, usuario_dev
from app.api.processos import CatalogoDep, RepoDep
from app.catalogo.banco import (
    TIPOS_BANCO,
    Descoberto,
    ErroDaIntegracao,
    ExecutorBanco,
    NomeInvalido,
    partes,
)
from app.catalogo.fontes import (
    CONEXAO_PRINCIPAL,
    MASCARA,
    NOME_HTTP,
    Conexao,
    ObjetoCatalogo,
    RegraFonteViolada,
)
from app.catalogo.simulado import ProcedureNaoLiberada
from app.construtor.definicao import Processo
from app.construtor.pacote import objetos_usados

router = APIRouter(prefix="/api/admin/fontes", tags=["fontes de dados"])
DevDep = Annotated[UsuarioLogado, Depends(usuario_dev)]
TipoUso = Literal["lista", "consulta", "acao", "responsavel"]
TipoBanco = Literal["postgresql", "mysql", "mssql", "oracle", "sqlite"]


class FonteSaida(BaseModel):
    nome: str
    origem: str  # sql (banco de dados), http ou exemplo
    tipo: str
    objeto: str
    descricao: str
    parametros: list[str]
    colunas: list[str]
    habilitado: bool
    em_uso: list[str] = []  # códigos dos processos que usam
    conexao: str = ""  # banco: de qual conexão ("" = a principal, da variável)
    metodo: str = ""
    url: str = ""
    cabecalhos: dict[str, str] = {}  # valores sempre mascarados
    caminho_resposta: str = ""
    atualizado_por: str | None = None


class ConexaoSaida(BaseModel):
    nome: str
    tipo: str
    tipo_nome: str
    servidor: str = ""
    porta: int | None = None
    banco: str = ""
    usuario: str = ""
    senha: str = ""  # sempre mascarada
    opcoes: dict[str, str] = {}
    principal: bool = False  # a da variável BPM_INTEGRACAO_SQL (não se edita pela tela)
    objetos: int = 0  # quantos objetos liberados dela


class TipoBancoSaida(BaseModel):
    id: str
    nome: str
    porta: int | None


class Fontes(BaseModel):
    conexoes: list[ConexaoSaida]
    tipos_banco: list[TipoBancoSaida]
    objetos: list[FonteSaida]
    processos: dict[str, str] = {}  # código → nome, para agrupar as fontes por processo


class ConexaoEntrada(BaseModel):
    nome: str = Field(min_length=2, max_length=40)
    tipo: TipoBanco
    servidor: str = Field("", max_length=255)
    porta: int | None = Field(None, ge=1, le=65535)
    banco: str = Field("", max_length=500)
    usuario: str = Field("", max_length=200)
    senha: str = Field("", max_length=500)
    opcoes: dict[str, str] = {}


class DescobertoSaida(BaseModel):
    nome: str
    objeto: str
    parametros: list[str]
    colunas: list[str]
    liberado: bool


class LiberarSql(BaseModel):
    nome: str = Field(min_length=1, max_length=260)  # esquema.nome, como o banco mostra
    conexao: str = CONEXAO_PRINCIPAL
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


def _versoes_atuais(repo: RepoDep) -> list[Processo]:
    """No ar, na homologação e em rascunho: tudo o que ainda pode usar uma fonte."""
    versoes = []
    for codigo in sorted(repo.codigos()):
        versoes += [
            v for v in (repo.obter(codigo), repo.homologacao(codigo), repo.rascunho(codigo)) if v
        ]
    return versoes


def _usos(repo: RepoDep) -> dict[str, list[str]]:
    usos: dict[str, list[str]] = {}
    for p in _versoes_atuais(repo):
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
        conexao=getattr(o, "conexao", "") if origem == "sql" else "",
        metodo=getattr(o, "metodo", "") if origem == "http" else "",
        url=getattr(o, "url", "") if origem == "http" else "",
        cabecalhos={k: MASCARA for k in getattr(o, "cabecalhos", {})},
        caminho_resposta=getattr(o, "caminho_resposta", ""),
        atualizado_por=getattr(o, "atualizado_por", None),
    )


def _conexoes(catalogo: CatalogoDep) -> list[ConexaoSaida]:
    contagem: dict[str, int] = {}
    for o in catalogo.fontes.listar():
        if o.origem == "sql":
            contagem[o.conexao] = contagem.get(o.conexao, 0) + 1
    saida = []
    if catalogo.principal is not None:
        dialeto = catalogo.principal.dialeto
        saida.append(
            ConexaoSaida(
                nome=CONEXAO_PRINCIPAL,
                tipo=dialeto,
                tipo_nome=TIPOS_BANCO[dialeto].nome if dialeto in TIPOS_BANCO else dialeto,
                principal=True,
                objetos=contagem.get(CONEXAO_PRINCIPAL, 0),
            )
        )
    for c in catalogo.fontes.conexoes():
        saida.append(
            ConexaoSaida(
                nome=c.nome,
                tipo=c.tipo,
                tipo_nome=TIPOS_BANCO[c.tipo].nome,
                servidor=c.servidor,
                porta=c.porta,
                banco=c.banco,
                usuario=c.usuario,
                senha=MASCARA if c.senha else "",
                opcoes=c.opcoes,
                objetos=contagem.get(c.nome, 0),
            )
        )
    return saida


@router.get("")
def listar(_eu: DevDep, catalogo: CatalogoDep, repo: RepoDep) -> Fontes:
    usos = _usos(repo)
    reais = {o.nome for o in catalogo.fontes.listar()}
    objetos = [_saida(o, o.origem, usos) for o in catalogo.fontes.listar()]
    objetos += [
        _saida(p, "exemplo", usos) for n, p in sorted(catalogo._exemplos.items()) if n not in reais
    ]
    tipos = [TipoBancoSaida(id=t.id, nome=t.nome, porta=t.porta) for t in TIPOS_BANCO.values()]
    processos: dict[str, str] = {}
    for p in _versoes_atuais(repo):
        processos.setdefault(p.codigo, p.nome)
    return Fontes(
        conexoes=_conexoes(catalogo), tipos_banco=tipos, objetos=objetos, processos=processos
    )


# ---------- conexões de banco ----------


@router.put("/conexoes")
def gravar_conexao(dados: ConexaoEntrada, eu: DevDep, catalogo: CatalogoDep) -> ConexaoSaida:
    """Cadastra ou edita uma conexão (a senha mascarada mantém a guardada)."""
    if dados.tipo != "sqlite" and not (dados.servidor.strip() and dados.banco.strip()):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Informe o servidor e o nome do banco."
        )
    if dados.tipo == "sqlite" and not dados.banco.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Informe o caminho do arquivo.")
    c = Conexao(
        nome=dados.nome.strip().lower(),
        tipo=dados.tipo,
        servidor=dados.servidor.strip(),
        porta=dados.porta,
        banco=dados.banco.strip(),
        usuario=dados.usuario.strip(),
        senha=dados.senha,
        opcoes={k.strip(): v.strip() for k, v in dados.opcoes.items() if k.strip()},
    )
    try:
        catalogo.fontes.gravar_conexao(c, eu.login)
    except RegraFonteViolada as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(erro)) from erro
    return next(x for x in _conexoes(catalogo) if x.nome == c.nome and not x.principal)


@router.delete("/conexoes/{nome}", status_code=status.HTTP_204_NO_CONTENT)
def remover_conexao(nome: str, _eu: DevDep, catalogo: CatalogoDep) -> None:
    if catalogo.fontes.conexao(nome) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conexão não encontrada")
    try:
        catalogo.fontes.remover_conexao(nome)
    except RegraFonteViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro


def _executor(catalogo: CatalogoDep, conexao: str) -> ExecutorBanco:
    ex = catalogo.executor(conexao)
    if ex is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Conexão não encontrada."
            if conexao
            else "A conexão principal não está configurada (BPM_INTEGRACAO_SQL).",
        )
    return ex


@router.post("/conexoes/testar")
def testar_conexao(conexao: str, _eu: DevDep, catalogo: CatalogoDep) -> dict[str, str]:
    try:
        _executor(catalogo, conexao).testar()
    except ErroDaIntegracao as erro:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Não conectou: {erro}") from erro
    return {"resultado": "Conectou."}


def _descobrir(catalogo: CatalogoDep, conexao: str) -> list[Descoberto]:
    ex = _executor(catalogo, conexao)
    try:
        return ex.descobrir()
    except ErroDaIntegracao as erro:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, f"Não deu para ler o banco: {erro}"
        ) from erro


def nome_no_catalogo(conexao: str, nome_banco: str) -> str:
    """Como os processos chamam o objeto: `conexão.esquema.nome` (a principal, sem a conexão)."""
    return f"{conexao}.{nome_banco}" if conexao else nome_banco


@router.get("/sql/descobrir")
def descobrir(
    _eu: DevDep, catalogo: CatalogoDep, conexao: str = CONEXAO_PRINCIPAL
) -> list[DescobertoSaida]:
    liberados = {
        o.nome_banco or o.nome
        for o in catalogo.fontes.listar()
        if o.origem == "sql" and o.conexao == conexao
    }
    return [
        DescobertoSaida(
            nome=d.nome,
            objeto=d.objeto,
            parametros=list(d.parametros),
            colunas=list(d.colunas),
            liberado=d.nome in liberados,
        )
        for d in _descobrir(catalogo, conexao)
    ]


def _do_banco(catalogo: CatalogoDep, conexao: str, nome: str) -> Descoberto:
    achados = _descobrir(catalogo, conexao)
    achado = next((d for d in achados if d.nome.lower() == nome.lower()), None)
    if achado is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{nome} não existe no banco.")
    return achado


@router.post("/sql", status_code=status.HTTP_201_CREATED)
def liberar_sql(dados: LiberarSql, eu: DevDep, catalogo: CatalogoDep, repo: RepoDep) -> FonteSaida:
    """Libera um objeto do banco: parâmetros e colunas lidos do próprio banco."""
    try:
        partes(dados.nome)
    except NomeInvalido as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nome inválido.") from erro
    d = _do_banco(catalogo, dados.conexao, dados.nome)
    if dados.tipo == "acao" and d.objeto != "proc":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Só procedures podem ser usadas como ação."
        )
    nome = nome_no_catalogo(dados.conexao, d.nome)
    anterior = catalogo.fontes.obter(nome)
    obj = ObjetoCatalogo(
        nome=nome,
        origem="sql",
        tipo=dados.tipo,
        objeto=d.objeto,
        descricao=dados.descricao.strip(),
        parametros=d.parametros,
        colunas=d.colunas,
        escalar=d.escalar,
        conexao=dados.conexao,
        nome_banco=d.nome,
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
    d = _do_banco(catalogo, obj.conexao, obj.nome_banco or obj.nome)
    novo = ObjetoCatalogo(
        **{
            **obj.__dict__,
            "objeto": d.objeto,
            "parametros": d.parametros,
            "colunas": d.colunas,
            "escalar": d.escalar,
            "nome_banco": d.nome,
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
