"""Dependências comuns das rotas: usuário logado e repositórios."""

import hashlib
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from pydantic import BaseModel, ValidationError

from app.config import Ambiente, Settings, get_settings
from app.infra.acessos import Acesso, LogAcessosMemoria, Resultado
from app.infra.anexos import AnexosMemoria
from app.infra.avisos import AvisosMemoria
from app.infra.email import CaixaEmails, EnviadorEmail
from app.infra.exemplos import funcoes_exemplo, usuarios_exemplo
from app.infra.funcoes import RepositorioFuncoesMemoria
from app.infra.usuarios import (
    AcessoRemovido,
    PerfilExterno,
    RegistroUsuario,
    RepositorioUsuarios,
    RepositorioUsuariosMemoria,
)

CHAVE_SESSAO = "usuario"
SettingsDep = Annotated[Settings, Depends(get_settings)]


def ambiente_exibido(request: Request, settings: Settings) -> str:
    """O ambiente de verdade; em desenvolvimento, "prod" se um admin ligou o modo produção.

    O modo muda a faixa, o login e o Construtor (só importa), como será em produção; os dados e
    as procedures continuam de desenvolvimento. Fora de `dev` não há troca.
    """
    if settings.ambiente == Ambiente.DESENVOLVIMENTO and getattr(
        request.app.state, "modo_producao", False
    ):
        return Ambiente.PRODUCAO.value
    return settings.ambiente.value


def edicao_de_processo(request: Request, settings: SettingsDep) -> None:
    """Em produção (de verdade ou no modo produção) os processos não são criados nem editados:
    vêm de homologação e entram no ar quando um segundo admin aprova o envio."""
    if ambiente_exibido(request, settings) == Ambiente.PRODUCAO.value:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Em produção os processos não são editados aqui: publique em homologação, teste e "
            "peça para levar a produção.",
        )


EdicaoLiberada = Depends(edicao_de_processo)


class UsuarioLogado(BaseModel):
    id: int
    login: str
    nome: str
    email: str | None
    grupos: list[str]
    eh_dev: bool  # admin (grupo do AD ou marcado na tela Usuários)
    perfil: str = "usuario"  # usuario ou admin
    marcas: list[str] = []  # subfunção: marcas inteiras a que a pessoa tem acesso
    lojas: list[str] = []  # subfunção: lojas avulsas, além das marcas
    tem_senha: bool = False  # entra com senha do sistema (pode trocá-la)
    trocar_senha: bool = False  # senha provisória: a tela pede uma nova antes de seguir


# Os repositórios trabalham na memória; o armazém grava tudo no banco (ver main.py)
_repo_memoria = RepositorioUsuariosMemoria(usuarios_exemplo())
_repo_funcoes = RepositorioFuncoesMemoria(funcoes_exemplo())
_log_acessos = LogAcessosMemoria()
_avisos = AvisosMemoria()
_anexos = AnexosMemoria()
_emails = CaixaEmails()
_enviador = EnviadorEmail(lambda: _emails, get_settings)


def get_emails() -> CaixaEmails:
    return _emails


def get_enviador() -> EnviadorEmail:
    return _enviador


def get_avisos() -> AvisosMemoria:
    return _avisos


def get_anexos() -> AnexosMemoria:
    return _anexos


def get_log_acessos() -> LogAcessosMemoria:
    return _log_acessos


def get_repositorio_funcoes() -> RepositorioFuncoesMemoria:
    return _repo_funcoes


def get_repositorio_usuarios() -> RepositorioUsuarios:
    return _repo_memoria


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def registrar_saida(request: Request) -> None:
    dados: dict[str, Any] | None = request.session.get(CHAVE_SESSAO)
    if dados:
        origem = str(request.session.get("origem") or "—")
        _log_acessos.registrar(
            Acesso(dados["login"], dados["nome"], Resultado.SAIU, origem, _ip(request))
        )


def iniciar_sessao(
    request: Request,
    perfil: PerfilExterno,
    repo: RepositorioUsuarios,
    settings: Settings,
    origem: str = "Login corporativo",
) -> UsuarioLogado:
    try:
        registro = repo.sincronizar(perfil)
    except AcessoRemovido as erro:
        _log_acessos.registrar(
            Acesso(perfil.login, perfil.nome, Resultado.BARRADO, origem, _ip(request))
        )
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seu acesso foi removido. Fale com um admin do sistema."
        ) from erro
    return abrir_sessao(request, registro, settings, origem)


def usuario_da_sessao(registro: RegistroUsuario, settings: Settings) -> UsuarioLogado:
    return UsuarioLogado(
        id=registro.id,
        login=registro.login,
        nome=registro.nome,
        email=registro.email,
        grupos=list(registro.grupos),
        eh_dev=registro.eh_admin(settings.grupo_dev),
        perfil=registro.perfil_efetivo(settings.grupo_dev),
        marcas=list(registro.marcas),
        lojas=list(registro.lojas),
        tem_senha=registro.senha_hash is not None,
        trocar_senha=registro.trocar_senha,
    )


def marca_da_senha(registro: RegistroUsuario) -> str:
    """Muda quando a senha muda: a sessão aberta com a senha antiga deixa de valer."""
    return hashlib.sha256((registro.senha_hash or "").encode()).hexdigest()[:16]


def gravar_sessao(request: Request, registro: RegistroUsuario, usuario: UsuarioLogado) -> None:
    request.session[CHAVE_SESSAO] = usuario.model_dump()
    request.session["senha"] = marca_da_senha(registro)


def abrir_sessao(
    request: Request, registro: RegistroUsuario, settings: Settings, origem: str
) -> UsuarioLogado:
    usuario = usuario_da_sessao(registro, settings)
    request.session.clear()
    gravar_sessao(request, registro, usuario)
    request.session["origem"] = origem  # como entrou (para o log da saída)
    _log_acessos.registrar(
        Acesso(usuario.login, usuario.nome, Resultado.ENTROU, origem, _ip(request))
    )
    return usuario


def usuario_atual(
    request: Request,
    repo: Annotated[RepositorioUsuarios, Depends(get_repositorio_usuarios)],
    settings: SettingsDep,
) -> UsuarioLogado:
    dados: dict[str, Any] | None = request.session.get(CHAVE_SESSAO)
    if not dados:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar")
    try:
        usuario = UsuarioLogado.model_validate(dados)
    except ValidationError:
        # Sessão de uma versão anterior do sistema: pede login de novo
        request.session.clear()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar") from None
    registro = repo.obter(usuario.id)
    if registro is None or not registro.ativo or registro.login != usuario.login:
        # acesso removido (ou usuário apagado) depois do login: a sessão aberta não vale mais
        request.session.clear()
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Seu acesso foi removido. Fale com um admin do sistema."
        )
    if request.session.get("senha") != marca_da_senha(registro):
        request.session.clear()  # a senha foi trocada ou redefinida depois deste login
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sua senha mudou. Entre de novo.")
    # acesso, funções e lojas sempre como estão agora (tirar o admin vale na hora)
    usuario = usuario_da_sessao(registro, settings)
    if usuario.trocar_senha and request.url.path not in _LIVRES_COM_SENHA_PROVISORIA:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Troque a sua senha provisória para continuar."
        )
    return usuario


# com senha provisória, só dá para ver quem é e trocar a senha
_LIVRES_COM_SENHA_PROVISORIA = {"/api/me", "/auth/senha"}


def usuario_dev(usuario: Annotated[UsuarioLogado, Depends(usuario_atual)]) -> UsuarioLogado:
    if not usuario.eh_dev:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Acesso restrito aos admins")
    return usuario


UsuarioDep = Annotated[UsuarioLogado, Depends(usuario_atual)]


def ver_homologacao(request: Request, settings: SettingsDep, usuario: UsuarioDep) -> bool:
    """Os admins testam a versão em homologação no Workspace; no modo produção ninguém a vê
    (a tela fica como produção: o processo continua como estava antes da alteração)."""
    return usuario.eh_dev and ambiente_exibido(request, settings) != Ambiente.PRODUCAO.value


VerHomologacaoDep = Annotated[bool, Depends(ver_homologacao)]


def em_producao(request: Request, settings: SettingsDep) -> bool:
    """A tela está como produção (de verdade ou no modo Produção): pedidos de teste da
    homologação não aparecem para ninguém."""
    return ambiente_exibido(request, settings) == Ambiente.PRODUCAO.value


EmProducaoDep = Annotated[bool, Depends(em_producao)]
RepoUsuariosDep = Annotated[RepositorioUsuarios, Depends(get_repositorio_usuarios)]
RepoFuncoesDep = Annotated[RepositorioFuncoesMemoria, Depends(get_repositorio_funcoes)]
LogAcessosDep = Annotated[LogAcessosMemoria, Depends(get_log_acessos)]
AvisosDep = Annotated[AvisosMemoria, Depends(get_avisos)]
AnexosDep = Annotated[AnexosMemoria, Depends(get_anexos)]
