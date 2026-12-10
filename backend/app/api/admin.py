"""Área de Administração: só desenvolvedores (grupo BPM_GRUPO_DEV).

A permissão é checada aqui na API; esconder o botão na tela é só conveniência.
Toda rota nova de administração entra neste router e herda a proteção.
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field

from app.api.deps import (
    LogAcessosDep,
    RepoFuncoesDep,
    RepoUsuariosDep,
    SettingsDep,
    UsuarioLogado,
    get_emails,
    usuario_dev,
)
from app.api.processos import LojasDep, RepoDep
from app.config import Ambiente
from app.construtor.definicao import Processo
from app.infra.funcoes import Funcao, FuncaoNaoEncontrada, RegraFuncaoViolada
from app.infra.lojas import LojaNaoEncontrada, RegraLojaViolada
from app.infra.lojas import RepositorioLojasMemoria as RepoLojas
from app.infra.senhas import SenhaFraca, conferir_forca, gerar_resumo
from app.infra.usuarios import RegistroUsuario, RegraUsuarioViolada, UsuarioNaoEncontrado

router = APIRouter(prefix="/api/admin", tags=["administração"], dependencies=[Depends(usuario_dev)])


class AreaAdmin(BaseModel):
    id: str
    titulo: str
    descricao: str
    fase: int
    disponivel: bool


AREAS = [
    AreaAdmin(
        id="usuarios",
        titulo="Usuários",
        descricao="Quem usa o sistema, o acesso de cada um e as funções.",
        fase=1,
        disponivel=True,
    ),
    AreaAdmin(
        id="construtor",
        titulo="Construtor de processos",
        descricao="Criar e publicar processos: etapas, formulários e regras.",
        fase=3,
        disponivel=True,
    ),
    AreaAdmin(
        id="catalogo",
        titulo="Fontes de dados",
        descricao="SQL Server e APIs liberados para listas, automações e responsáveis.",
        fase=2,
        disponivel=True,
    ),
]


@router.get("/areas")
def areas() -> list[AreaAdmin]:
    return AREAS


# ---------- Modo produção / desenvolvimento ----------


class ModoAmbiente(BaseModel):
    modo: Literal["dev", "prod"]


@router.put("/modo")
def trocar_modo(entrada: ModoAmbiente, request: Request, settings: SettingsDep) -> ModoAmbiente:
    """Só em desenvolvimento: mostra o sistema como em produção (sem a faixa), para todos.

    É só visual; fora de `dev` a troca é recusada (o ambiente vem da configuração).
    """
    if settings.ambiente != Ambiente.DESENVOLVIMENTO:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "O modo só pode ser trocado no ambiente de desenvolvimento."
        )
    request.app.state.modo_producao = entrada.modo == "prod"
    return entrada


# ---------- Usuários ----------

DevDep = Annotated[UsuarioLogado, Depends(usuario_dev)]
PerfilTela = Literal["usuario", "admin"]


class UsuarioAdmin(BaseModel):
    id: int
    login: str
    nome: str
    email: str | None
    perfil: str  # efetivo: admin pelo grupo do AD conta como admin
    perfil_marcado: str  # o que foi escolhido na tela
    admin_pelo_grupo: bool
    marcas: list[str]  # subfunção: marcas inteiras
    lojas: list[str]  # subfunção: lojas avulsas
    total_lojas: int  # lojas a que a pessoa tem acesso (marcas + avulsas)
    funcoes: list[str] = []  # ids das funções de que a pessoa faz parte
    cadastrado_por: str | None
    criado_em: datetime
    ultimo_login_em: datetime | None
    tem_senha: bool = False  # entra com senha do sistema
    trocar_senha: bool = False  # senha provisória, ainda não trocada


class NovoUsuario(BaseModel):
    email: EmailStr
    nome: str | None = Field(None, max_length=200)
    # senha provisória (a pessoa troca no 1º acesso); vazia = só entra pelo login corporativo
    senha: str | None = Field(None, max_length=200)
    perfil: PerfilTela = "usuario"
    funcoes: list[str] = []
    marcas: list[str] = []
    lojas: list[str] = []


class MudancaPerfil(BaseModel):
    perfil: PerfilTela


class Subfuncao(BaseModel):
    marcas: list[str] = []
    lojas: list[str] = []


class FuncoesDaPessoa(BaseModel):
    funcoes: list[str] = []


class Espelho(BaseModel):
    de: int  # id do usuário de quem as funções e a subfunção são copiadas


class AcessoSaida(BaseModel):
    em: datetime
    login: str
    nome: str
    resultado: str
    origem: str
    ip: str | None


class EventoUsuarioSaida(BaseModel):
    em: datetime
    por: str
    alvo: str
    acao: str
    perfil: str
    marcas: list[str]
    lojas: list[str]


class Loja(BaseModel):
    id: str
    nome: str
    marca: str
    origem: str = "sistema"  # "sistema" (procedure) ou "bpm" (cadastrada na tela)
    criada_por: str | None = None


class NovaLoja(BaseModel):
    nome: str
    marca: str


def _todas_lojas(lojas: RepoLojas) -> list[Loja]:
    return [
        Loja(id=x.id, nome=x.nome, marca=x.marca, origem=x.origem, criada_por=x.criada_por)
        for x in lojas.listar()
    ]


def lojas_do_gerente(
    marcas: tuple[str, ...], lojas: tuple[str, ...], catalogo: RepoLojas
) -> list[str]:
    """Lojas da subfunção: todas as das marcas (inclusive as que abrirem depois) + as avulsas."""
    return sorted({x.id for x in _todas_lojas(catalogo) if x.marca in marcas} | set(lojas))


def _conferir(
    marcas: list[str], lojas: list[str], catalogo: RepoLojas
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    todas = _todas_lojas(catalogo)
    if set(marcas) - {x.marca for x in todas}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Marca inexistente.")
    if set(lojas) - {x.id for x in todas}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Loja inexistente.")
    # loja avulsa de uma marca que já está inteira é redundante
    marcas_lojas = {x.id: x.marca for x in todas}
    return tuple(marcas), tuple(x for x in lojas if marcas_lojas[x] not in marcas)


def _saida(r: RegistroUsuario, grupo_dev: str, catalogo: RepoLojas) -> UsuarioAdmin:
    return UsuarioAdmin(
        id=r.id,
        login=r.login,
        nome=r.nome,
        email=r.email,
        perfil=r.perfil_efetivo(grupo_dev),
        perfil_marcado=r.perfil,
        admin_pelo_grupo=grupo_dev in r.grupos,
        marcas=list(r.marcas),
        lojas=list(r.lojas),
        total_lojas=len(lojas_do_gerente(r.marcas, r.lojas, catalogo)),
        cadastrado_por=r.cadastrado_por,
        criado_em=r.criado_em,
        ultimo_login_em=r.ultimo_login_em,
        tem_senha=r.senha_hash is not None,
        trocar_senha=r.trocar_senha,
    )


@router.get("/lojas")
def lojas(catalogo: LojasDep) -> list[Loja]:
    return _todas_lojas(catalogo)


@router.post("/lojas", status_code=status.HTTP_201_CREATED)
def criar_loja(dados: NovaLoja, eu: DevDep, catalogo: LojasDep) -> Loja:
    try:
        x = catalogo.criar(dados.nome, dados.marca, por=eu.login)
    except RegraLojaViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    return Loja(id=x.id, nome=x.nome, marca=x.marca, origem=x.origem, criada_por=x.criada_por)


@router.put("/lojas/{codigo}")
def editar_loja(codigo: str, dados: NovaLoja, catalogo: LojasDep) -> Loja:
    try:
        x = catalogo.editar(codigo, dados.nome, dados.marca)
    except LojaNaoEncontrada as erro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loja não encontrada") from erro
    except RegraLojaViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    return Loja(id=x.id, nome=x.nome, marca=x.marca, origem=x.origem, criada_por=x.criada_por)


@router.delete("/lojas/{codigo}", status_code=status.HTTP_204_NO_CONTENT)
def apagar_loja(codigo: str, catalogo: LojasDep, repo: RepoUsuariosDep) -> None:
    quem = [u.nome for u in repo.listar() if codigo in u.lojas]
    if quem:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Esta loja está na subfunção de " + ", ".join(quem) + ". Tire dela antes de apagar.",
        )
    try:
        catalogo.remover(codigo)
    except LojaNaoEncontrada as erro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loja não encontrada") from erro
    except RegraLojaViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro


@router.get("/usuarios")
def listar_usuarios(
    repo: RepoUsuariosDep, settings: SettingsDep, catalogo: LojasDep, funcoes: RepoFuncoesDep
) -> list[UsuarioAdmin]:
    todas = funcoes.listar()
    return [
        _saida(r, settings.grupo_dev, catalogo).model_copy(
            update={"funcoes": [f.id for f in todas if r.login in f.membros]}
        )
        for r in repo.listar()
    ]


def _com_funcoes(saida: UsuarioAdmin, funcoes: RepoFuncoesDep) -> UsuarioAdmin:
    ids = [f.id for f in funcoes.listar() if saida.login in f.membros]
    return saida.model_copy(update={"funcoes": ids})


def _conferir_funcoes(ids: list[str], funcoes: RepoFuncoesDep) -> tuple[str, ...]:
    if any(funcoes.obter(f) is None for f in ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Função inexistente.")
    return tuple(ids)


@router.post("/usuarios", status_code=status.HTTP_201_CREATED)
def cadastrar_usuario(
    dados: NovoUsuario,
    eu: DevDep,
    repo: RepoUsuariosDep,
    settings: SettingsDep,
    catalogo: LojasDep,
    funcoes: RepoFuncoesDep,
) -> UsuarioAdmin:
    ids = _conferir_funcoes(dados.funcoes, funcoes)
    senha = (dados.senha or "").strip()
    if senha:
        try:
            conferir_forca(senha)
        except SenhaFraca as erro:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(erro)) from erro
    try:
        marcas, lojas_ = _conferir(dados.marcas, dados.lojas, catalogo)
        r = repo.cadastrar(str(dados.email), dados.perfil, marcas, lojas_, por=eu.login)
    except RegraUsuarioViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    if dados.nome and dados.nome.strip():
        r.nome = dados.nome.strip()
    if senha:
        r = repo.definir_senha(r.id, gerar_resumo(senha), True, por=eu.login)
    funcoes.definir_da_pessoa(r.login, ids)
    return _com_funcoes(_saida(r, settings.grupo_dev, catalogo), funcoes)


@router.patch("/usuarios/{usuario_id}")
def mudar_perfil(
    usuario_id: int,
    dados: MudancaPerfil,
    eu: DevDep,
    repo: RepoUsuariosDep,
    settings: SettingsDep,
    catalogo: LojasDep,
    funcoes: RepoFuncoesDep,
) -> UsuarioAdmin:
    try:
        r = repo.definir_perfil(
            usuario_id, dados.perfil, por=eu.login, grupo_dev=settings.grupo_dev
        )
    except UsuarioNaoEncontrado as erro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuário não encontrado") from erro
    except RegraUsuarioViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    return _com_funcoes(_saida(r, settings.grupo_dev, catalogo), funcoes)


class SenhaProvisoria(BaseModel):
    senha: str = Field(min_length=1, max_length=200)


@router.post("/usuarios/{usuario_id}/senha")
def definir_senha_provisoria(
    usuario_id: int,
    dados: SenhaProvisoria,
    eu: DevDep,
    repo: RepoUsuariosDep,
    settings: SettingsDep,
    catalogo: LojasDep,
    funcoes: RepoFuncoesDep,
) -> UsuarioAdmin:
    """Senha provisória (cadastro ou "esqueci a senha"): a pessoa troca no próximo acesso."""
    try:
        conferir_forca(dados.senha)
        r = repo.definir_senha(usuario_id, gerar_resumo(dados.senha), True, por=eu.login)
    except SenhaFraca as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(erro)) from erro
    except UsuarioNaoEncontrado as erro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuário não encontrado") from erro
    return _com_funcoes(_saida(r, settings.grupo_dev, catalogo), funcoes)


@router.put("/usuarios/{usuario_id}/subfuncao")
def mudar_subfuncao(
    usuario_id: int,
    dados: Subfuncao,
    eu: DevDep,
    repo: RepoUsuariosDep,
    settings: SettingsDep,
    catalogo: LojasDep,
    funcoes: RepoFuncoesDep,
) -> UsuarioAdmin:
    marcas, lojas_ = _conferir(dados.marcas, dados.lojas, catalogo)
    try:
        r = repo.definir_subfuncao(usuario_id, marcas, lojas_, por=eu.login)
    except UsuarioNaoEncontrado as erro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuário não encontrado") from erro
    return _com_funcoes(_saida(r, settings.grupo_dev, catalogo), funcoes)


@router.put("/usuarios/{usuario_id}/funcoes")
def mudar_funcoes(
    usuario_id: int,
    dados: FuncoesDaPessoa,
    repo: RepoUsuariosDep,
    settings: SettingsDep,
    catalogo: LojasDep,
    funcoes: RepoFuncoesDep,
) -> UsuarioAdmin:
    r = next((u for u in repo.listar() if u.id == usuario_id), None)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuário não encontrado")
    funcoes.definir_da_pessoa(r.login, _conferir_funcoes(dados.funcoes, funcoes))
    return _com_funcoes(_saida(r, settings.grupo_dev, catalogo), funcoes)


@router.post("/usuarios/{usuario_id}/espelhar")
def espelhar_usuario(
    usuario_id: int,
    dados: Espelho,
    eu: DevDep,
    repo: RepoUsuariosDep,
    settings: SettingsDep,
    catalogo: LojasDep,
    funcoes: RepoFuncoesDep,
) -> UsuarioAdmin:
    """A pessoa fica com as mesmas funções e subfunção de outra (o acesso não é copiado)."""
    ativos = {u.id: u for u in repo.listar() if u.ativo}
    alvo, origem = ativos.get(usuario_id), ativos.get(dados.de)
    if alvo is None or origem is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuário não encontrado")
    if alvo.id == origem.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Escolha outra pessoa para copiar.")
    ids = tuple(f.id for f in funcoes.listar() if origem.login in f.membros)
    funcoes.definir_da_pessoa(alvo.login, ids)
    r = repo.definir_subfuncao(alvo.id, origem.marcas, origem.lojas, por=eu.login)
    return _com_funcoes(_saida(r, settings.grupo_dev, catalogo), funcoes)


@router.delete("/usuarios/{usuario_id}", status_code=status.HTTP_204_NO_CONTENT)
def remover_usuario(
    usuario_id: int,
    eu: DevDep,
    repo: RepoUsuariosDep,
    funcoes: RepoFuncoesDep,
    settings: SettingsDep,
) -> None:
    try:
        r = repo.remover(usuario_id, por=eu.login, grupo_dev=settings.grupo_dev)
    except UsuarioNaoEncontrado as erro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuário não encontrado") from erro
    except RegraUsuarioViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    funcoes.tirar_pessoa(r.login)


@router.post("/usuarios/{usuario_id}/apagar", status_code=status.HTTP_204_NO_CONTENT)
def apagar_usuario(
    usuario_id: int,
    eu: DevDep,
    repo: RepoUsuariosDep,
    funcoes: RepoFuncoesDep,
    settings: SettingsDep,
    processos: RepoDep,
) -> None:
    """Apaga de vez. Quem já pediu ou cuidou de algum pedido só pode ter o acesso removido."""
    r = next((u for u in repo.listar() if u.id == usuario_id), None)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuário não encontrado")
    if any(
        i.solicitante == r.login
        or any(r.login in t.responsaveis or t.concluida_por == r.login for t in i.tarefas)
        for i in processos.todas_instancias()
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{r.nome} aparece em pedidos, por isso não pode ser apagado. Use Remover acesso.",
        )
    try:
        repo.apagar(usuario_id, por=eu.login, grupo_dev=settings.grupo_dev)
    except UsuarioNaoEncontrado as erro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuário não encontrado") from erro
    except RegraUsuarioViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    funcoes.tirar_pessoa(r.login)


@router.get("/usuarios/historico")
def historico_usuarios(repo: RepoUsuariosDep) -> list[EventoUsuarioSaida]:
    return [
        EventoUsuarioSaida(
            em=e.em,
            por=e.por,
            alvo=e.alvo,
            acao=e.acao,
            perfil=e.perfil,
            marcas=list(e.marcas),
            lojas=list(e.lojas),
        )
        for e in repo.historico()
    ]


@router.get("/acessos")
def log_de_acessos(log: LogAcessosDep) -> list[AcessoSaida]:
    return [
        AcessoSaida(
            em=a.em, login=a.login, nome=a.nome, resultado=a.resultado, origem=a.origem, ip=a.ip
        )
        for a in log.listar()
    ]


# ---------- E-mails ----------


class DestinatarioSaida(BaseModel):
    nome: str
    email: str | None


class EmailSaida(BaseModel):
    id: int
    em: datetime
    para: list[DestinatarioSaida]
    assunto: str
    texto: str
    protocolo: str | None
    link: str | None
    situacao: str  # simulado, enviando, enviado, erro ou sem_destinatario
    erro: str | None
    desviado_para: str | None


class ConfigEmail(BaseModel):
    smtp: bool  # há servidor configurado (senão, tudo é simulado)
    servidor: str | None
    remetente: str
    desvio: str | None


class Emails(BaseModel):
    config: ConfigEmail
    emails: list[EmailSaida]


@router.get("/emails")
def emails_enviados(settings: SettingsDep) -> Emails:
    return Emails(
        config=ConfigEmail(
            smtp=bool(settings.smtp_servidor),
            servidor=settings.smtp_servidor,
            remetente=settings.smtp_remetente,
            desvio=settings.email_desvio,
        ),
        emails=[
            EmailSaida(
                id=e.id,
                em=e.em,
                para=[DestinatarioSaida(nome=d.nome, email=d.email) for d in e.para],
                assunto=e.assunto,
                texto=e.texto,
                protocolo=e.protocolo,
                link=e.link,
                situacao=e.situacao,
                erro=e.erro,
                desviado_para=e.desviado_para,
            )
            for e in get_emails().listar()
        ],
    )


# ---------- Funções ----------


class FuncaoSaida(BaseModel):
    id: str
    nome: str
    membros: list[str]
    tem_subfuncao: bool
    criada_por: str | None
    criada_em: datetime


class FuncaoEntrada(BaseModel):
    nome: str
    membros: list[str] = []
    tem_subfuncao: bool | None = None  # na criação, vazio = não tem


def _funcao(f: Funcao) -> FuncaoSaida:
    return FuncaoSaida(
        id=f.id,
        nome=f.nome,
        membros=list(f.membros),
        tem_subfuncao=f.tem_subfuncao,
        criada_por=f.criada_por,
        criada_em=f.criada_em,
    )


def _membros_validos(membros: list[str], usuarios: RepoUsuariosDep) -> tuple[str, ...]:
    logins = {u.login for u in usuarios.listar()}
    if set(membros) - logins:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Pessoa não cadastrada.")
    return tuple(membros)


@router.get("/funcoes")
def listar_funcoes(funcoes: RepoFuncoesDep) -> list[FuncaoSaida]:
    return [_funcao(f) for f in funcoes.listar()]


@router.post("/funcoes", status_code=status.HTTP_201_CREATED)
def criar_funcao(
    dados: FuncaoEntrada, eu: DevDep, funcoes: RepoFuncoesDep, usuarios: RepoUsuariosDep
) -> FuncaoSaida:
    try:
        f = funcoes.criar(
            dados.nome,
            _membros_validos(dados.membros, usuarios),
            por=eu.login,
            tem_subfuncao=bool(dados.tem_subfuncao),
        )
    except RegraFuncaoViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    return _funcao(f)


@router.put("/funcoes/{funcao_id}")
def alterar_funcao(
    funcao_id: str, dados: FuncaoEntrada, funcoes: RepoFuncoesDep, usuarios: RepoUsuariosDep
) -> FuncaoSaida:
    try:
        f = funcoes.atualizar(
            funcao_id,
            dados.nome,
            _membros_validos(dados.membros, usuarios),
            tem_subfuncao=dados.tem_subfuncao,
        )
    except FuncaoNaoEncontrada as erro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Função não encontrada") from erro
    except RegraFuncaoViolada as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    return _funcao(f)


def _usa_funcao(p: Processo, funcao_id: str) -> bool:
    resps = [e.responsavel for e in p.etapas] + [r.responsavel for r in p.raias]
    return p.funcao_cancelar == funcao_id or any(
        r is not None and r.funcao == funcao_id for r in resps
    )


@router.delete("/funcoes/{funcao_id}", status_code=status.HTTP_204_NO_CONTENT)
def apagar_funcao(funcao_id: str, funcoes: RepoFuncoesDep, processos: RepoDep) -> None:
    usada_em = sorted(
        codigo
        for codigo in processos.codigos()
        if any(
            p is not None and _usa_funcao(p, funcao_id)
            for p in (processos.obter(codigo), processos.rascunho(codigo))
        )
    )
    if usada_em:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Esta função está em uso no(s) processo(s) " + ", ".join(usada_em) + ".",
        )
    try:
        funcoes.remover(funcao_id)
    except FuncaoNaoEncontrada as erro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Função não encontrada") from erro
